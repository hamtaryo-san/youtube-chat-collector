"""
スケジューラー - 配信情報を定期的に取得してジョブキューに追加

30分ごとに実行され、以下の処理を行う：
1. channels.yamlから監視対象チャンネルを読み込み
2. 各チャンネルの配信予定・配信中の動画を取得
3. 新しい配信があればジョブとしてDBに追加
"""

import logging
import time
import signal
import sys
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional
from googleapiclient.errors import HttpError

from config import Config
from config_loader import load_config, CollectorConfig
from youtube_client import YouTubeAPIClient
from holodex_client import HolodexAPIClient
from database import DatabaseManager

logger = logging.getLogger(__name__)


class StreamScheduler:
    """配信スケジューラー"""

    def __init__(self, config_path: str = 'channels.yaml'):
        """
        スケジューラーの初期化

        Args:
            config_path: 設定ファイルのパス
        """
        self.config_path = config_path
        self.config = load_config(config_path)
        self.youtube_client = YouTubeAPIClient()
        self.holodex_client = None
        if self.config.holodex.enabled and Config.HOLODEX_API_KEY:
            self.holodex_client = HolodexAPIClient()
        self.db_manager = DatabaseManager(Config.DATABASE_URL)
        self.running = True

        # シグナルハンドラの設定
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        logger.info("スケジューラーを初期化しました")

    def _signal_handler(self, signum, frame):
        """シグナルハンドラ"""
        logger.info(f"シグナル {signum} を受信しました。停止中...")
        self.running = False

    def fetch_streams_from_channel(self, channel_id: str) -> List[Dict[str, Any]]:
        """
        特定のチャンネルから配信情報を取得

        Args:
            channel_id: チャンネルID

        Returns:
            配信情報のリスト
        """
        streams = []

        try:
            # YouTube Data APIで配信予定・配信中の動画を検索
            request = self.youtube_client.youtube.search().list(
                part='id,snippet',
                channelId=channel_id,
                eventType='live',  # ライブ配信中
                type='video',
                maxResults=5
            )
            response = request.execute()

            for item in response.get('items', []):
                video_id = item['id']['videoId']
                snippet = item['snippet']

                # 動画の詳細情報を取得（開始時刻など）
                video_info = self.youtube_client.get_video_info(video_id, fetch_description=True)

                if video_info and video_info.get('live_chat_id'):
                    streams.append(video_info)
                    logger.info(f"配信を発見: {video_info['title']}")

            # upcoming（配信予定）も検索
            request_upcoming = self.youtube_client.youtube.search().list(
                part='id,snippet',
                channelId=channel_id,
                eventType='upcoming',  # 配信予定
                type='video',
                maxResults=5
            )
            response_upcoming = request_upcoming.execute()

            for item in response_upcoming.get('items', []):
                video_id = item['id']['videoId']

                # 動画の詳細情報を取得
                video_info = self.youtube_client.get_video_info(video_id, fetch_description=True)

                if video_info:
                    streams.append(video_info)
                    logger.info(f"配信予定を発見: {video_info['title']}")

        except HttpError as e:
            logger.error(f"YouTube API エラー (チャンネル: {channel_id}): {e}")

        return streams

    def fetch_streams_from_holodex(self) -> List[Dict[str, Any]]:
        """
        Holodexから配信情報を取得

        Returns:
            配信情報のリスト
        """
        if not self.holodex_client or not self.config.holodex.enabled:
            return []

        streams = []

        try:
            for org in self.config.holodex.organizations:
                logger.info(f"Holodexから配信を取得中: {org}")

                # ライブ配信中を取得
                live_streams = self.holodex_client.get_live_streams(
                    org=org,
                    status='live'
                )

                # 配信予定を取得
                upcoming_streams = self.holodex_client.get_live_streams(
                    org=org,
                    status='upcoming',
                    max_upcoming_hours=self.config.holodex.max_upcoming_hours
                )

                all_streams = live_streams + upcoming_streams

                for stream in all_streams:
                    video_id = stream.get('id')
                    if not video_id:
                        continue

                    # YouTube APIで詳細情報を取得
                    video_info = self.youtube_client.get_video_info(video_id, fetch_description=True)

                    if video_info:
                        streams.append(video_info)
                        logger.info(f"Holodexから配信を発見: {video_info['title']}")

        except Exception as e:
            logger.error(f"Holodex APIエラー: {e}")

        return streams

    def create_jobs_from_streams(self, streams: List[Dict[str, Any]]):
        """
        配信情報からジョブを作成

        Args:
            streams: 配信情報のリスト
        """
        session = self.db_manager.get_session()

        try:
            for stream in streams:
                started_at = stream.get('started_at')

                # フリーチャット（started_atがNULL）をスキップ
                if started_at is None:
                    logger.info(f"フリーチャットをスキップ: {stream.get('title', 'Unknown')}")
                    continue

                # 24時間以上前の配信をスキップ
                if isinstance(started_at, datetime):
                    # タイムゾーンを考慮した比較
                    now_utc = datetime.now(timezone.utc)
                    # started_atがnaiveな場合はUTCとして扱う
                    if started_at.tzinfo is None:
                        started_at = started_at.replace(tzinfo=timezone.utc)

                    hours_ago = (now_utc - started_at).total_seconds() / 3600
                    if hours_ago > 24:
                        logger.info(f"古い配信をスキップ（{hours_ago:.1f}時間前）: {stream.get('title', 'Unknown')}")
                        continue

                    # データベース保存用にタイムゾーン情報を削除（naive datetimeとしてUTCで保存）
                    # PostgreSQLはnaive datetimeをローカルタイムゾーンとして解釈するため、
                    # UTCに変換してからタイムゾーン情報を削除する
                    started_at_utc = started_at.astimezone(timezone.utc).replace(tzinfo=None)
                else:
                    started_at_utc = started_at

                # ジョブデータの作成
                job_data = {
                    'video_id': stream['video_id'],
                    'channel_id': stream['channel_id'],
                    'channel_name': stream.get('channel_name'),
                    'title': stream.get('title'),
                    'scheduled_start_time': started_at_utc,
                    'status': 'pending'
                }

                # ジョブを作成（重複チェックは create_job 内で行われる）
                self.db_manager.create_job(session, job_data)

        finally:
            session.close()

    def run_once(self):
        """1回だけスケジューリング処理を実行"""
        logger.info("配信情報の取得を開始...")

        all_streams = []

        # チャンネルごとに配信情報を取得
        for channel in self.config.get_enabled_channels():
            logger.info(f"チャンネルを監視中: {channel.name or channel.channel_id}")
            streams = self.fetch_streams_from_channel(channel.channel_id)
            all_streams.extend(streams)

        # Holodexからも取得
        if self.config.holodex.enabled:
            holodex_streams = self.fetch_streams_from_holodex()
            all_streams.extend(holodex_streams)

        # 重複を排除（video_idでユニーク化）
        unique_streams = {}
        for stream in all_streams:
            video_id = stream['video_id']
            if video_id not in unique_streams:
                unique_streams[video_id] = stream

        logger.info(f"合計 {len(unique_streams)} 件の配信を発見しました")

        # ジョブを作成
        if unique_streams:
            self.create_jobs_from_streams(list(unique_streams.values()))

        logger.info("配信情報の取得が完了しました")

    def run(self):
        """スケジューラーを実行（常駐）"""
        logger.info(f"スケジューラーを起動しました（間隔: {self.config.scheduler.interval_minutes}分）")

        while self.running:
            try:
                self.run_once()

                # 次回実行まで待機
                interval_seconds = self.config.scheduler.interval_minutes * 60
                logger.info(f"次回実行まで {self.config.scheduler.interval_minutes} 分待機します...")

                # 待機中もシグナルに応答できるように、短い間隔でチェック
                elapsed = 0
                while elapsed < interval_seconds and self.running:
                    time.sleep(min(10, interval_seconds - elapsed))
                    elapsed += 10

            except KeyboardInterrupt:
                logger.info("キーボード割り込みを検出しました")
                break
            except Exception as e:
                logger.error(f"スケジューラーでエラーが発生しました: {e}", exc_info=True)
                logger.info("60秒後に再試行します...")
                time.sleep(60)

        logger.info("スケジューラーを停止しました")


def main():
    """メイン関数"""
    import argparse

    parser = argparse.ArgumentParser(description='YouTube Chat Collector Scheduler')
    parser.add_argument('--config', default='channels.yaml', help='設定ファイルのパス')
    parser.add_argument('--once', action='store_true', help='1回だけ実行して終了')

    args = parser.parse_args()

    # ロギング設定
    logging.basicConfig(
        level=getattr(logging, Config.LOG_LEVEL),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    # スケジューラーの起動
    scheduler = StreamScheduler(config_path=args.config)

    if args.once:
        # 1回だけ実行
        scheduler.run_once()
    else:
        # 常駐実行
        scheduler.run()


if __name__ == '__main__':
    main()
