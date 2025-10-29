"""
チャットコレクター - YouTubeライブチャットの収集メインロジック
"""
import logging
import time
from typing import Optional, List
from datetime import datetime
from googleapiclient.errors import HttpError

from config import Config
from youtube_client import YouTubeAPIClient
from holodex_client import HolodexAPIClient
from database import DatabaseManager

logger = logging.getLogger(__name__)


class ChatCollector:
    """YouTubeライブチャット収集システム"""

    def __init__(
        self,
        youtube_api_key: Optional[str] = None,
        holodex_api_key: Optional[str] = None,
        database_url: Optional[str] = None
    ):
        """
        コレクターの初期化

        Args:
            youtube_api_key: YouTube Data API キー
            holodex_api_key: Holodex API キー（オプション）
            database_url: データベースURL
        """
        self.youtube_client = YouTubeAPIClient(youtube_api_key)
        self.holodex_client = HolodexAPIClient(holodex_api_key) if holodex_api_key else None
        self.db_manager = DatabaseManager(database_url or Config.DATABASE_URL)

        logger.info("ChatCollectorを初期化しました")

    def collect_from_video_id(self, video_id: str, max_iterations: Optional[int] = None):
        """
        指定された動画IDからチャットを収集

        Args:
            video_id: YouTube動画ID
            max_iterations: 最大ポーリング回数（Noneの場合は配信終了まで継続）
        """
        logger.info(f"チャット収集を開始: {video_id}")

        # データベースに配信情報が存在するかチェック（概要欄取得の判定用）
        session = self.db_manager.get_session()
        try:
            existing_stream = self.db_manager.get_live_stream(session, video_id)
            is_first_time = existing_stream is None

            # 動画情報を取得（初回のみ概要欄も取得）
            video_info = self.youtube_client.get_video_info(video_id, fetch_description=is_first_time)
            if not video_info:
                logger.error(f"動画情報の取得に失敗しました: {video_id}")
                return

            live_chat_id = video_info.get('live_chat_id')
            if not live_chat_id:
                logger.error(f"ライブチャットIDが見つかりません: {video_id}")
                return

            # データベースに配信情報を保存
            self.db_manager.save_live_stream(session, video_info)
            if is_first_time:
                logger.info(f"配信情報を初回保存（概要欄含む）: {video_info['title']}")
            else:
                logger.info(f"配信情報を更新: {video_info['title']}")

            # 収集ステータスを取得
            status = self.db_manager.get_collection_status(session, video_id)
            next_page_token = status.next_page_token if status else None

            # チャットメッセージのポーリング
            iteration = 0
            last_status_check = 0  # 配信ステータス確認用カウンター

            while True:
                if max_iterations and iteration >= max_iterations:
                    logger.info(f"最大ポーリング回数に到達: {max_iterations}")
                    break

                try:
                    # 60回に1回は配信ステータスを再確認（upcomingがliveになったかチェック）
                    # 2秒間隔の場合、約2分に1回の確認
                    if iteration > 0 and iteration % 60 == 0:
                        updated_video_info = self.youtube_client.get_video_info(video_id, fetch_description=False)
                        if updated_video_info:
                            old_status = video_info.get('status')
                            new_status = updated_video_info.get('status')

                            if old_status != new_status:
                                logger.info(f"配信ステータスが変更されました: {old_status} -> {new_status}")
                                self.db_manager.save_live_stream(session, updated_video_info)
                                video_info = updated_video_info

                            # 配信が終了していたら収集を停止
                            if new_status == 'ended':
                                logger.info(f"配信が終了しました: {video_id}")
                                self.db_manager.deactivate_collection(session, video_id)
                                break

                    # チャットメッセージを取得
                    result = self.youtube_client.get_live_chat_messages(
                        live_chat_id=live_chat_id,
                        page_token=next_page_token
                    )

                    # メッセージを保存
                    self._save_messages(session, video_id, result)

                    # 削除イベントを保存
                    self._save_deleted_events(session, video_id, live_chat_id, result)

                    # Banイベントを保存
                    self._save_banned_events(session, video_id, live_chat_id, result)

                    # 収集ステータスを更新
                    next_page_token = result['next_page_token']
                    polling_interval_ms = result['polling_interval_ms']
                    self.db_manager.update_collection_status(
                        session=session,
                        video_id=video_id,
                        live_chat_id=live_chat_id,
                        next_page_token=next_page_token,
                        polling_interval_ms=polling_interval_ms
                    )

                    iteration += 1
                    logger.info(
                        f"ポーリング #{iteration} 完了 - "
                        f"次のポーリングまで {polling_interval_ms/1000:.1f}秒待機"
                    )

                    # 次のポーリングまで待機
                    time.sleep(polling_interval_ms / 1000.0)

                except HttpError as e:
                    if e.resp.status == 404:
                        logger.info(f"ライブチャットが終了しました: {video_id}")
                        self.db_manager.deactivate_collection(session, video_id)
                        break
                    elif e.resp.status == 403:
                        logger.error("APIクォータ制限に到達しました")
                        error_msg = "API quota exceeded"
                        self.db_manager.update_collection_status(
                            session, video_id, live_chat_id, error=error_msg
                        )
                        break
                    else:
                        logger.error(f"YouTube API エラー: {e}")
                        self.db_manager.update_collection_status(
                            session, video_id, live_chat_id, error=str(e)
                        )
                        time.sleep(30)  # エラー時は30秒待機
                        continue

                except KeyboardInterrupt:
                    logger.info("ユーザーによる中断")
                    break

                except Exception as e:
                    logger.error(f"予期しないエラー: {e}", exc_info=True)
                    self.db_manager.update_collection_status(
                        session, video_id, live_chat_id, error=str(e)
                    )
                    time.sleep(30)
                    continue

        finally:
            session.close()

        logger.info(f"チャット収集を終了: {video_id}")

    def collect_from_holodex(
        self,
        org: Optional[str] = None,
        channel_id: Optional[str] = None,
        max_streams: int = 10
    ):
        """
        Holodex APIからライブ配信を取得してチャットを収集

        Args:
            org: 組織名（例: 'Hololive', 'Nijisanji'）
            channel_id: 特定のチャンネルID
            max_streams: 最大収集配信数
        """
        if not self.holodex_client:
            logger.error("Holodex APIクライアントが初期化されていません")
            return

        logger.info("Holodexからライブ配信を取得中...")

        # ライブ配信一覧を取得
        live_streams = self.holodex_client.get_live_streams(
            org=org,
            channel_id=channel_id,
            status='live'
        )

        if not live_streams:
            logger.info("現在ライブ配信中の動画はありません")
            return

        # 最大配信数でフィルタ
        streams_to_collect = live_streams[:max_streams]
        logger.info(f"{len(streams_to_collect)}件の配信からチャットを収集します")

        for stream in streams_to_collect:
            video_id = stream.get('id')
            if video_id:
                logger.info(f"配信開始: {stream.get('title', 'Unknown')}")
                self.collect_from_video_id(video_id, max_iterations=None)

    def _save_messages(self, session, video_id: str, result: dict):
        """チャットメッセージを保存"""
        messages = result.get('messages', [])
        if not messages:
            return

        # video_idを各メッセージに追加
        for msg in messages:
            msg['video_id'] = video_id

        saved_count = self.db_manager.bulk_save_chat_messages(session, messages)
        if saved_count > 0:
            logger.info(f"{saved_count}件の新しいメッセージを保存しました")

    def _save_deleted_events(self, session, video_id: str, live_chat_id: str, result: dict):
        """削除イベントを保存"""
        deleted_events = result.get('deleted_events', [])
        for event in deleted_events:
            event_data = {
                'video_id': video_id,
                'live_chat_id': live_chat_id,
                'deleted_message_id': event.get('deleted_message_id'),
                'deleted_at': event.get('published_at') or datetime.utcnow()
            }
            self.db_manager.save_deleted_event(session, event_data)

    def _save_banned_events(self, session, video_id: str, live_chat_id: str, result: dict):
        """Banイベントを保存"""
        banned_events = result.get('banned_events', [])
        for event in banned_events:
            event_data = {
                'video_id': video_id,
                'live_chat_id': live_chat_id,
                'banned_user_channel_id': event.get('banned_user_channel_id'),
                'banned_user_name': event.get('banned_user_name'),
                'banned_user_image_url': event.get('banned_user_image_url'),
                'ban_type': event.get('ban_type'),
                'ban_duration_seconds': event.get('ban_duration_seconds'),
                'banned_at': event.get('published_at') or datetime.utcnow()
            }
            self.db_manager.save_banned_event(session, event_data)

    def get_statistics(self, video_id: str) -> dict:
        """
        収集統計を取得

        Args:
            video_id: YouTube動画ID

        Returns:
            統計情報の辞書
        """
        session = self.db_manager.get_session()
        try:
            message_count = self.db_manager.get_message_count_by_video(session, video_id)
            deleted_events = self.db_manager.get_deleted_messages_by_video(session, video_id)
            banned_events = self.db_manager.get_banned_users_by_video(session, video_id)

            stats = {
                'video_id': video_id,
                'total_messages': message_count,
                'deleted_messages': len(deleted_events),
                'banned_users': len(banned_events)
            }

            logger.info(f"統計情報: {stats}")
            return stats

        finally:
            session.close()


def main():
    """メイン関数 - CLIエントリーポイント"""
    import argparse

    parser = argparse.ArgumentParser(description='YouTube Live Chat Collector')
    parser.add_argument('--video-id', help='収集する動画ID')
    parser.add_argument('--holodex-org', help='Holodexの組織名 (例: Hololive)')
    parser.add_argument('--holodex-channel', help='Holodexのチャンネル ID')
    parser.add_argument('--max-iterations', type=int, help='最大ポーリング回数')
    parser.add_argument('--stats', help='統計情報を表示する動画ID')

    args = parser.parse_args()

    # ロギング設定
    logging.basicConfig(
        level=getattr(logging, Config.LOG_LEVEL),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    # コレクター初期化
    collector = ChatCollector()

    if args.stats:
        # 統計情報を表示
        stats = collector.get_statistics(args.stats)
        print("\n=== 収集統計 ===")
        print(f"動画ID: {stats['video_id']}")
        print(f"総メッセージ数: {stats['total_messages']}")
        print(f"削除されたメッセージ数: {stats['deleted_messages']}")
        print(f"Banされたユーザー数: {stats['banned_users']}")

    elif args.video_id:
        # 特定の動画からチャットを収集
        collector.collect_from_video_id(args.video_id, args.max_iterations)

    elif args.holodex_org or args.holodex_channel:
        # Holodexからチャットを収集
        collector.collect_from_holodex(
            org=args.holodex_org,
            channel_id=args.holodex_channel
        )

    else:
        parser.print_help()


if __name__ == '__main__':
    main()
