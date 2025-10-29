"""
デーモン - スケジューラーとワーカーを統合管理

このスクリプトは以下の処理を行います：
1. データベースの初期化
2. スケジューラーとワーカーを別スレッドで起動
3. シグナルハンドリング
4. プロセス監視
"""

import logging
import signal
import sys
import threading
from typing import Optional

from config import Config
from models import init_database
from scheduler import StreamScheduler
from worker import CollectionWorker

logger = logging.getLogger(__name__)


class CollectorDaemon:
    """収集デーモン - スケジューラーとワーカーを統合管理"""

    def __init__(self, config_path: str = 'channels.yaml', num_workers: int = 1):
        """
        デーモンの初期化

        Args:
            config_path: 設定ファイルのパス
            num_workers: ワーカー数
        """
        self.config_path = config_path
        self.num_workers = num_workers
        self.scheduler: Optional[StreamScheduler] = None
        self.workers: list[CollectionWorker] = []
        self.threads: list[threading.Thread] = []
        self.running = True

        # シグナルハンドラの設定
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        logger.info(f"デーモンを初期化しました（ワーカー数: {num_workers}）")

    def _signal_handler(self, signum, frame):
        """シグナルハンドラ"""
        logger.info(f"シグナル {signum} を受信しました。全プロセスを停止中...")
        self.running = False

        # スケジューラーを停止
        if self.scheduler:
            self.scheduler.running = False

        # 全ワーカーを停止
        for worker in self.workers:
            worker.running = False

    def init_database(self):
        """データベースの初期化"""
        logger.info("データベースを初期化中...")
        try:
            init_database(Config.DATABASE_URL)
            logger.info("データベースの初期化が完了しました")
        except Exception as e:
            logger.error(f"データベースの初期化に失敗しました: {e}")
            raise

    def start_scheduler(self):
        """スケジューラーを起動"""
        logger.info("スケジューラーを起動中...")

        self.scheduler = StreamScheduler(config_path=self.config_path)

        def run_scheduler():
            try:
                self.scheduler.run()
            except Exception as e:
                logger.error(f"スケジューラーでエラーが発生しました: {e}", exc_info=True)

        scheduler_thread = threading.Thread(target=run_scheduler, name="Scheduler", daemon=True)
        scheduler_thread.start()
        self.threads.append(scheduler_thread)

        logger.info("スケジューラーを起動しました")

    def start_workers(self):
        """ワーカーを起動"""
        logger.info(f"{self.num_workers}個のワーカーを起動中...")

        for i in range(self.num_workers):
            worker = CollectionWorker(
                worker_id=f"worker-{i+1}",
                config_path=self.config_path
            )
            self.workers.append(worker)

            def run_worker(w):
                try:
                    w.run()
                except Exception as e:
                    logger.error(f"ワーカー {w.worker_id} でエラーが発生しました: {e}", exc_info=True)

            worker_thread = threading.Thread(
                target=run_worker,
                args=(worker,),
                name=f"Worker-{i+1}",
                daemon=True
            )
            worker_thread.start()
            self.threads.append(worker_thread)

        logger.info(f"{self.num_workers}個のワーカーを起動しました")

    def run(self):
        """デーモンを実行"""
        logger.info("YouTube Chat Collector デーモンを起動します")

        try:
            # データベースの初期化
            self.init_database()

            # スケジューラーを起動
            self.start_scheduler()

            # ワーカーを起動
            self.start_workers()

            logger.info("全プロセスが起動しました。Ctrl+C で停止します。")

            # メインスレッドで待機
            while self.running:
                # 全スレッドが生きているかチェック
                for thread in self.threads:
                    if not thread.is_alive():
                        logger.warning(f"スレッド {thread.name} が停止しています")

                # 1秒ごとにチェック
                threading.Event().wait(1)

        except KeyboardInterrupt:
            logger.info("キーボード割り込みを検出しました")
        except Exception as e:
            logger.error(f"予期しないエラーが発生しました: {e}", exc_info=True)
        finally:
            self.shutdown()

    def shutdown(self):
        """シャットダウン処理"""
        logger.info("シャットダウン中...")

        self.running = False

        # スケジューラーを停止
        if self.scheduler:
            self.scheduler.running = False

        # 全ワーカーを停止
        for worker in self.workers:
            worker.running = False

        # 全スレッドの終了を待機（最大10秒）
        for thread in self.threads:
            thread.join(timeout=10)
            if thread.is_alive():
                logger.warning(f"スレッド {thread.name} のシャットダウンがタイムアウトしました")

        logger.info("シャットダウンが完了しました")


def main():
    """メイン関数"""
    import argparse

    parser = argparse.ArgumentParser(
        description='YouTube Chat Collector Daemon',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用例:
  # デフォルト設定で起動（ワーカー1個）
  python daemon.py

  # ワーカー数を指定
  python daemon.py --workers 3

  # カスタム設定ファイルを使用
  python daemon.py --config my_channels.yaml
        """
    )

    parser.add_argument(
        '--config',
        default='channels.yaml',
        help='設定ファイルのパス（デフォルト: channels.yaml）'
    )
    parser.add_argument(
        '--workers',
        type=int,
        default=1,
        help='ワーカー数（デフォルト: 1）'
    )

    args = parser.parse_args()

    # ロギング設定 - 既存ハンドラを完全にクリアしてから設定
    root_logger = logging.getLogger()

    # 既存の全ハンドラを削除
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
        handler.close()

    # ログレベル設定
    root_logger.setLevel(getattr(logging, Config.LOG_LEVEL))

    # フォーマッター作成
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

    # 標準出力ハンドラのみ（systemdがファイルに記録する）
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # デーモンの起動
    daemon = CollectorDaemon(
        config_path=args.config,
        num_workers=args.workers
    )

    daemon.run()


if __name__ == '__main__':
    main()
