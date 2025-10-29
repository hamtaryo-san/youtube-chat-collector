"""
YouTube Data API クライアント - ライブチャットメッセージの取得
"""
import logging
from typing import Optional, Dict, List, Any
from datetime import datetime
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from config import Config

logger = logging.getLogger(__name__)


class YouTubeAPIClient:
    """YouTube Data API v3 クライアント"""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or Config.YOUTUBE_API_KEY
        if not self.api_key:
            raise ValueError("YouTube API keyが設定されていません")

        self.youtube = build(
            Config.YOUTUBE_API_SERVICE_NAME,
            Config.YOUTUBE_API_VERSION,
            developerKey=self.api_key
        )
        logger.info("YouTube API クライアントを初期化しました")

    def get_video_info(self, video_id: str, fetch_description: bool = False) -> Optional[Dict[str, Any]]:
        """
        動画情報とliveChatIdを取得

        Args:
            video_id: YouTube動画ID
            fetch_description: 概要欄も取得するか（quota節約のため初回のみTrueを推奨）

        Returns:
            動画情報の辞書（liveChatIdを含む）
        """
        try:
            request = self.youtube.videos().list(
                part='snippet,liveStreamingDetails',
                id=video_id
            )
            response = request.execute()

            if not response.get('items'):
                logger.warning(f"動画が見つかりません: {video_id}")
                return None

            item = response['items'][0]
            snippet = item.get('snippet', {})
            live_streaming_details = item.get('liveStreamingDetails', {})

            video_info = {
                'video_id': video_id,
                'channel_id': snippet.get('channelId'),
                'channel_name': snippet.get('channelTitle'),
                'title': snippet.get('title'),
                'live_chat_id': live_streaming_details.get('activeLiveChatId'),
                'started_at': self._parse_datetime(live_streaming_details.get('actualStartTime')),
                'ended_at': self._parse_datetime(live_streaming_details.get('actualEndTime')),
            }

            # 概要欄は必要な場合のみ取得（quota節約）
            if fetch_description:
                video_info['description'] = snippet.get('description')
                logger.info(f"概要欄も取得しました（文字数: {len(video_info['description'] or '')}）")

            # ライブステータスの判定
            if live_streaming_details.get('actualEndTime'):
                video_info['status'] = 'ended'
            elif live_streaming_details.get('actualStartTime'):
                video_info['status'] = 'live'
            else:
                video_info['status'] = 'upcoming'

            logger.info(f"動画情報を取得: {video_id} - {video_info['title']}")
            return video_info

        except HttpError as e:
            logger.error(f"YouTube API エラー (動画情報取得): {e}")
            return None

    def get_live_chat_messages(
        self,
        live_chat_id: str,
        page_token: Optional[str] = None,
        max_results: int = 2000
    ) -> Dict[str, Any]:
        """
        ライブチャットメッセージを取得

        Args:
            live_chat_id: ライブチャットID
            page_token: ページトークン（継続取得用）
            max_results: 最大取得件数（200-2000）

        Returns:
            チャットメッセージと次のページ情報を含む辞書
        """
        try:
            request_params = {
                'liveChatId': live_chat_id,
                'part': 'id,snippet,authorDetails',
                'maxResults': min(max_results, Config.MAX_RESULTS_PER_REQUEST)
            }

            if page_token:
                request_params['pageToken'] = page_token

            request = self.youtube.liveChatMessages().list(**request_params)
            response = request.execute()

            result = {
                'messages': [],
                'deleted_events': [],
                'banned_events': [],
                'next_page_token': response.get('nextPageToken'),
                'polling_interval_ms': response.get('pollingIntervalMillis', Config.DEFAULT_POLLING_INTERVAL_MS),
                'total_results': len(response.get('items', []))
            }

            # メッセージの解析
            for item in response.get('items', []):
                message_data = self._parse_message(item, live_chat_id)
                if message_data:
                    # イベントタイプで振り分け（削除イベント、Banイベント、通常メッセージ）
                    if 'deleted_message_id' in message_data:
                        result['deleted_events'].append(message_data)
                    elif 'banned_user_channel_id' in message_data:
                        result['banned_events'].append(message_data)
                    else:
                        result['messages'].append(message_data)

            logger.info(
                f"チャットメッセージを取得: {result['total_results']}件 "
                f"(メッセージ: {len(result['messages'])}, "
                f"削除: {len(result['deleted_events'])}, "
                f"Ban: {len(result['banned_events'])})"
            )

            return result

        except HttpError as e:
            if e.resp.status == 403:
                logger.error("APIクォータ制限に到達した可能性があります")
            elif e.resp.status == 404:
                logger.warning(f"ライブチャットが見つかりません: {live_chat_id}")
            else:
                logger.error(f"YouTube API エラー (チャット取得): {e}")
            raise

    def _parse_message(self, item: Dict[str, Any], live_chat_id: str) -> Optional[Dict[str, Any]]:
        """
        APIレスポンスからメッセージデータを解析

        Args:
            item: APIレスポンスのアイテム
            live_chat_id: ライブチャットID

        Returns:
            解析されたメッセージデータ
        """
        snippet = item.get('snippet', {})
        author_details = item.get('authorDetails', {})
        message_type = snippet.get('type')

        # メッセージタイプ別の処理
        if message_type == 'textMessageEvent':
            return {
                'id': item.get('id'),
                'live_chat_id': live_chat_id,
                'published_at': self._parse_datetime(snippet.get('publishedAt')),
                'author_channel_id': author_details.get('channelId'),
                'author_name': author_details.get('displayName'),
                'author_image_url': author_details.get('profileImageUrl'),
                'message_type': 'textMessageEvent',
                'message_text': snippet.get('textMessageDetails', {}).get('messageText'),
                'is_moderator': author_details.get('isChatModerator', False),
                'is_verified': author_details.get('isVerified', False),
                'is_member': author_details.get('isChatSponsor', False),
            }

        elif message_type == 'superChatEvent':
            super_chat_details = snippet.get('superChatDetails', {})
            return {
                'id': item.get('id'),
                'live_chat_id': live_chat_id,
                'published_at': self._parse_datetime(snippet.get('publishedAt')),
                'author_channel_id': author_details.get('channelId'),
                'author_name': author_details.get('displayName'),
                'author_image_url': author_details.get('profileImageUrl'),
                'message_type': 'superChatEvent',
                'message_text': super_chat_details.get('userComment'),
                'super_chat_amount': super_chat_details.get('amountMicros'),
                'super_chat_currency': super_chat_details.get('currency'),
                'is_moderator': author_details.get('isChatModerator', False),
                'is_verified': author_details.get('isVerified', False),
                'is_member': author_details.get('isChatSponsor', False),
            }

        elif message_type == 'messageDeletedEvent':
            deleted_details = snippet.get('messageDeletedDetails', {})
            return {
                'deleted_message_id': deleted_details.get('deletedMessageId'),
                'published_at': self._parse_datetime(snippet.get('publishedAt')),
            }

        elif message_type == 'userBannedEvent':
            banned_details = snippet.get('userBannedDetails', {})
            banned_user = banned_details.get('bannedUserDetails', {})
            return {
                'banned_user_channel_id': banned_user.get('channelId'),
                'banned_user_name': banned_user.get('displayName'),
                'banned_user_image_url': banned_user.get('profileImageUrl'),
                'ban_type': banned_details.get('banType'),
                'ban_duration_seconds': banned_details.get('banDurationSeconds'),
                'published_at': self._parse_datetime(snippet.get('publishedAt')),
            }

        else:
            # その他のイベントタイプ（membershipGiftingEvent等）
            logger.debug(f"未対応のメッセージタイプ: {message_type}")
            return None

    @staticmethod
    def _parse_datetime(datetime_str: Optional[str]) -> Optional[datetime]:
        """ISO 8601形式の日時文字列をdatetimeオブジェクトに変換"""
        if not datetime_str:
            return None
        try:
            # YouTube APIはISO 8601形式（例: 2024-01-01T12:00:00Z）
            return datetime.fromisoformat(datetime_str.replace('Z', '+00:00'))
        except (ValueError, AttributeError):
            logger.warning(f"日時の解析に失敗: {datetime_str}")
            return None


if __name__ == '__main__':
    # テスト用
    logging.basicConfig(level=logging.INFO)

    try:
        client = YouTubeAPIClient()
        print("YouTube APIクライアントのテストが完了しました")

        # 動画情報取得のテスト（実際の動画IDを指定してテスト可能）
        # video_info = client.get_video_info('your_video_id')
        # print(video_info)

    except Exception as e:
        print(f"エラー: {e}")
