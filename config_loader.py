"""
設定ファイル（channels.yaml）の読み込みモジュール
"""
import yaml
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class ChannelConfig:
    """チャンネル設定"""
    channel_id: str
    name: Optional[str] = None
    enabled: bool = True
    notes: Optional[str] = None


@dataclass
class HolodexConfig:
    """Holodex設定"""
    enabled: bool = False
    organizations: List[str] = None
    max_upcoming_hours: int = 12

    def __post_init__(self):
        if self.organizations is None:
            self.organizations = []


@dataclass
class SchedulerConfig:
    """スケジューラー設定"""
    interval_minutes: int = 60
    start_before_minutes: int = 10


@dataclass
class CollectorConfig:
    """収集システム全体の設定"""
    channels: List[ChannelConfig]
    holodex: HolodexConfig
    scheduler: SchedulerConfig

    def get_enabled_channels(self) -> List[ChannelConfig]:
        """有効なチャンネルのリストを取得"""
        return [ch for ch in self.channels if ch.enabled]


class ConfigLoader:
    """設定ファイル読み込みクラス"""

    def __init__(self, config_path: str = 'channels.yaml'):
        self.config_path = Path(config_path)

    def load(self) -> CollectorConfig:
        """設定ファイルを読み込む"""
        if not self.config_path.exists():
            logger.error(f"設定ファイルが見つかりません: {self.config_path}")
            raise FileNotFoundError(f"設定ファイルが見つかりません: {self.config_path}")

        with open(self.config_path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        if not data:
            logger.error("設定ファイルが空です")
            raise ValueError("設定ファイルが空です")

        # チャンネル設定の解析
        channels = []
        for ch_data in data.get('channels', []):
            channel = ChannelConfig(
                channel_id=ch_data['channel_id'],
                name=ch_data.get('name'),
                enabled=ch_data.get('enabled', True),
                notes=ch_data.get('notes')
            )
            channels.append(channel)

        # Holodex設定の解析
        holodex_data = data.get('holodex', {})
        holodex = HolodexConfig(
            enabled=holodex_data.get('enabled', False),
            organizations=holodex_data.get('organizations', []),
            max_upcoming_hours=holodex_data.get('max_upcoming_hours', 12)
        )

        # スケジューラー設定の解析
        scheduler_data = data.get('scheduler', {})
        scheduler = SchedulerConfig(
            interval_minutes=scheduler_data.get('interval_minutes', 60),
            start_before_minutes=scheduler_data.get('start_before_minutes', 10)
        )

        config = CollectorConfig(
            channels=channels,
            holodex=holodex,
            scheduler=scheduler
        )

        logger.info(f"設定ファイルを読み込みました: {len(channels)}チャンネル")
        logger.info(f"有効なチャンネル: {len(config.get_enabled_channels())}件")
        logger.info(f"Holodex統合: {'有効' if holodex.enabled else '無効'}")
        logger.info(f"チェック間隔: {scheduler.interval_minutes}分")

        return config

    def validate(self, config: CollectorConfig) -> bool:
        """設定の妥当性をチェック"""
        if not config.channels and not config.holodex.enabled:
            logger.error("監視対象チャンネルが設定されていません")
            return False

        enabled_channels = config.get_enabled_channels()
        if not enabled_channels and not config.holodex.enabled:
            logger.warning("有効なチャンネルがありません（Holodexも無効）")
            return False

        # チャンネルIDの形式チェック
        for ch in enabled_channels:
            if not ch.channel_id or len(ch.channel_id) < 10:
                logger.error(f"不正なチャンネルID: {ch.channel_id}")
                return False

        # スケジューラー設定のチェック
        if config.scheduler.interval_minutes < 1:
            logger.error("interval_minutesは1以上である必要があります")
            return False

        if config.scheduler.start_before_minutes < 0:
            logger.error("start_before_minutesは0以上である必要があります")
            return False

        logger.info("設定の妥当性チェックをパスしました")
        return True


def load_config(config_path: str = 'channels.yaml') -> CollectorConfig:
    """設定ファイルを読み込む（ヘルパー関数）"""
    loader = ConfigLoader(config_path)
    config = loader.load()

    if not loader.validate(config):
        raise ValueError("設定ファイルに問題があります")

    return config


if __name__ == '__main__':
    # テスト用
    logging.basicConfig(level=logging.INFO)

    try:
        config = load_config()
        print("\n=== 設定情報 ===")
        print(f"有効なチャンネル数: {len(config.get_enabled_channels())}")
        for ch in config.get_enabled_channels():
            print(f"  - {ch.name or ch.channel_id}")
        print(f"\nHolodex: {'有効' if config.holodex.enabled else '無効'}")
        print(f"チェック間隔: {config.scheduler.interval_minutes}分")
    except Exception as e:
        print(f"エラー: {e}")
