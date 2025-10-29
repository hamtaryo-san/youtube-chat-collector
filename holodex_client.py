"""
Holodex API クライアント - VTuber配信情報の取得
"""
import logging
from typing import Optional, List, Dict, Any
import requests
from config import Config

logger = logging.getLogger(__name__)


class HolodexAPIClient:
    """Holodex API v2 クライアント"""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or Config.HOLODEX_API_KEY
        self.base_url = Config.HOLODEX_API_BASE_URL
        self.headers = {
            'X-APIKEY': self.api_key
        } if self.api_key else {}

        if not self.api_key:
            logger.warning("Holodex API keyが設定されていません。一部機能が制限される可能性があります。")
        else:
            logger.info("Holodex APIクライアントを初期化しました")

    def get_live_streams(
        self,
        org: Optional[str] = None,
        channel_id: Optional[str] = None,
        status: str = 'live',
        max_upcoming_hours: int = 48
    ) -> List[Dict[str, Any]]:
        """
        ライブ配信一覧を取得

        Args:
            org: 組織名 (例: 'Hololive', 'Nijisanji')
            channel_id: 特定のチャンネルID
            status: 配信ステータス ('live', 'upcoming', 'past')
            max_upcoming_hours: 今後の配信を取得する時間範囲（時間単位）

        Returns:
            配信情報のリスト
        """
        try:
            params = {
                'status': status,
                'max_upcoming_hours': max_upcoming_hours,
                'type': 'stream'
            }

            if org:
                params['org'] = org
            if channel_id:
                params['channel_id'] = channel_id

            response = requests.get(
                f"{self.base_url}/live",
                headers=self.headers,
                params=params,
                timeout=10
            )
            response.raise_for_status()

            streams = response.json()
            logger.info(f"Holodexから{len(streams)}件の配信情報を取得しました (status: {status})")

            return streams

        except requests.RequestException as e:
            logger.error(f"Holodex API エラー (配信一覧取得): {e}")
            return []

    def get_video_info(self, video_id: str) -> Optional[Dict[str, Any]]:
        """
        特定の動画情報を取得

        Args:
            video_id: YouTube動画ID

        Returns:
            動画情報の辞書
        """
        try:
            response = requests.get(
                f"{self.base_url}/videos/{video_id}",
                headers=self.headers,
                timeout=10
            )
            response.raise_for_status()

            video_info = response.json()
            logger.info(f"Holodexから動画情報を取得: {video_id}")

            return video_info

        except requests.RequestException as e:
            logger.error(f"Holodex API エラー (動画情報取得): {e}")
            return None

    def get_channel_info(self, channel_id: str) -> Optional[Dict[str, Any]]:
        """
        チャンネル情報を取得

        Args:
            channel_id: YouTubeチャンネルID

        Returns:
            チャンネル情報の辞書
        """
        try:
            response = requests.get(
                f"{self.base_url}/channels/{channel_id}",
                headers=self.headers,
                timeout=10
            )
            response.raise_for_status()

            channel_info = response.json()
            logger.info(f"Holodexからチャンネル情報を取得: {channel_id}")

            return channel_info

        except requests.RequestException as e:
            logger.error(f"Holodex API エラー (チャンネル情報取得): {e}")
            return None

    def search_videos(
        self,
        query: Optional[str] = None,
        org: Optional[str] = None,
        channel_id: Optional[str] = None,
        topic: Optional[str] = None,
        limit: int = 25
    ) -> List[Dict[str, Any]]:
        """
        動画を検索

        Args:
            query: 検索クエリ
            org: 組織名
            channel_id: チャンネルID
            topic: トピック
            limit: 取得件数制限

        Returns:
            動画情報のリスト
        """
        try:
            params = {
                'limit': limit,
                'type': 'stream'
            }

            if query:
                params['q'] = query
            if org:
                params['org'] = org
            if channel_id:
                params['channel_id'] = channel_id
            if topic:
                params['topic'] = topic

            response = requests.get(
                f"{self.base_url}/search/videoSearch",
                headers=self.headers,
                params=params,
                timeout=10
            )
            response.raise_for_status()

            videos = response.json()
            logger.info(f"Holodex検索結果: {len(videos)}件")

            return videos

        except requests.RequestException as e:
            logger.error(f"Holodex API エラー (動画検索): {e}")
            return []

    @staticmethod
    def extract_video_ids(streams: List[Dict[str, Any]]) -> List[str]:
        """
        配信情報リストからvideo IDを抽出

        Args:
            streams: Holodex APIから取得した配信情報のリスト

        Returns:
            video IDのリスト
        """
        return [stream.get('id') for stream in streams if stream.get('id')]


if __name__ == '__main__':
    # テスト用
    logging.basicConfig(level=logging.INFO)

    try:
        client = HolodexAPIClient()
        print("Holodex APIクライアントのテストが完了しました")

        # ライブ配信取得のテスト
        # live_streams = client.get_live_streams(org='Hololive', status='live')
        # print(f"現在のライブ配信数: {len(live_streams)}")

    except Exception as e:
        print(f"エラー: {e}")
