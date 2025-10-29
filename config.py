"""
設定ファイル - 環境変数とアプリケーション設定を管理
"""
import os
from dotenv import load_dotenv

# .envファイルから環境変数を読み込み
load_dotenv()


class Config:
    """アプリケーション設定クラス"""

    # YouTube Data API設定
    YOUTUBE_API_KEY = os.getenv('YOUTUBE_API_KEY')
    YOUTUBE_API_SERVICE_NAME = 'youtube'
    YOUTUBE_API_VERSION = 'v3'

    # Holodex API設定
    HOLODEX_API_KEY = os.getenv('HOLODEX_API_KEY')
    HOLODEX_API_BASE_URL = 'https://holodex.net/api/v2'

    # データベース設定
    DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///youtube_chats.db')

    # ログ設定
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')

    # ポーリング設定
    DEFAULT_POLLING_INTERVAL_MS = 5000  # デフォルト5秒
    MAX_RESULTS_PER_REQUEST = 2000  # YouTube APIの最大値

    @classmethod
    def validate(cls):
        """必須設定のバリデーション"""
        if not cls.YOUTUBE_API_KEY:
            raise ValueError("YOUTUBE_API_KEY が設定されていません。.envファイルを確認してください。")

        return True


# 設定のバリデーション
if __name__ == '__main__':
    Config.validate()
    print("設定のバリデーションが完了しました。")
