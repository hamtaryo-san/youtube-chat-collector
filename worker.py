"""
ワーカー - ジョブキューからジョブを取得してチャット収集を実行

処理の流れ：
1. データベースから pending 状態のジョブを取得
2. 配信開始時刻の check_before_minutes 分前になったらジョブを実行
3. collector.collect_from_video_id() でチャット収集
4. 配信終了を検知したら completed に更新
"""

import logging
import time
import signal
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from googleapiclient.errors import HttpError

from config import Config
from config_loader import load_config
from database import DatabaseManager
from collector import ChatCollector
from models import CollectionJob

logger = logging.getLogger(__name__)


class CollectionWorker:
    """収集ワーカー"""

    def __init__(self, worker_id: Optional[str] = None, config_path: str = 'channels.yaml'):
        """
        ワーカーの初期化

        Args:
            worker_id: ワーカーID（Noneの場合は自動生成）
            config_path: 設定ファイルのパス
        """
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self.config = load_config(config_path)
        self.db_manager = DatabaseManager(Config.DATABASE_URL)
        self.collector = ChatCollector()
        self.running = True
        self.current_job: Optional[CollectionJob] = None

        # シグナルハンドラの設定
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        logger.info(f"ワーカーを初期化しました: {self.worker_id}")

    def _signal_handler(self, signum, frame):
        """シグナルハンドラ"""
        logger.info(f"シグナル {signum} を受信しました。停止中...")
        self.running = False

        # 現在実行中のジョブがあれば failed に更新
        if self.current_job:
            session = self.db_manager.get_session()
            try:
                self.db_manager.update_job_status(
                    session,
                    self.current_job.id,
                    'failed',
                    error_message='Worker stopped by signal'
                )
            finally:
                session.close()

    def should_start_job(self, job: CollectionJob) -> bool:
        """
        ジョブを開始すべきかチェック

        Args:
            job: チェック対象のジョブ

        Returns:
            開始すべき場合True
        """
        if not job.scheduled_start_time:
            # 開始時刻が不明な場合はすぐに開始
            return True

        # 開始時刻の X 分前になったら開始
        start_before = timedelta(minutes=self.config.scheduler.start_before_minutes)
        target_time = job.scheduled_start_time - start_before

        # タイムゾーンを考慮した現在時刻
        now = datetime.now(timezone.utc)

        # target_timeがnaiveな場合はUTCとして扱う
        if target_time.tzinfo is None:
            target_time = target_time.replace(tzinfo=timezone.utc)

        return now >= target_time

    def execute_job(self, job: CollectionJob):
        """
        ジョブを実行

        Args:
            job: 実行するジョブ
        """
        session = self.db_manager.get_session()

        try:
            logger.info(f"ジョブを開始: {job.video_id} - {job.title}")

            # ジョブステータスを running に更新
            self.db_manager.update_job_status(
                session,
                job.id,
                'running',
                worker_id=self.worker_id
            )

            self.current_job = job

            # チャット収集を実行
            # max_iterations=Noneで配信終了まで継続
            self.collector.collect_from_video_id(job.video_id, max_iterations=None)

            # 正常終了
            self.db_manager.update_job_status(
                session,
                job.id,
                'completed'
            )

            logger.info(f"ジョブが完了しました: {job.video_id}")

        except HttpError as e:
            error_msg = f"YouTube API エラー: {e}"
            logger.error(error_msg)

            # リトライ可能かチェック
            if job.retry_count < job.max_retries:
                self.db_manager.update_job_status(
                    session,
                    job.id,
                    'pending',  # リトライのため pending に戻す
                    error_message=error_msg
                )
                logger.info(f"ジョブをリトライキューに戻しました: {job.video_id}")
            else:
                self.db_manager.update_job_status(
                    session,
                    job.id,
                    'failed',
                    error_message=error_msg
                )
                logger.error(f"ジョブが最大リトライ回数に達しました: {job.video_id}")

        except Exception as e:
            error_msg = f"予期しないエラー: {e}"
            logger.error(error_msg, exc_info=True)

            self.db_manager.update_job_status(
                session,
                job.id,
                'failed',
                error_message=error_msg
            )

        finally:
            self.current_job = None
            session.close()

    def run_once(self):
        """1回だけワーカー処理を実行"""
        session = self.db_manager.get_session()

        try:
            # タイムアウトしたジョブをクリーンアップ
            self.db_manager.cleanup_stale_jobs(session, timeout_minutes=120)

            # pending 状態のジョブを取得
            pending_jobs = self.db_manager.get_pending_jobs(session, limit=10)

            if not pending_jobs:
                logger.debug("実行可能なジョブがありません")
                return

            # 実行すべきジョブを探す
            job_to_execute = None
            for job in pending_jobs:
                if not self.running:
                    break

                if self.should_start_job(job):
                    job_to_execute = job
                    break  # 1回につき1ジョブだけ実行
                else:
                    # まだ開始時刻になっていない
                    if job.scheduled_start_time:
                        wait_minutes = (job.scheduled_start_time - datetime.now(timezone.utc)).total_seconds() / 60
                        logger.debug(
                            f"ジョブ {job.video_id} は開始時刻まであと {wait_minutes:.1f} 分です"
                        )

        finally:
            session.close()

        # セッションをクローズしてからジョブを実行
        if job_to_execute:
            self.execute_job(job_to_execute)

    def run(self):
        """ワーカーを実行（常駐）"""
        logger.info(f"ワーカーを起動しました: {self.worker_id}")

        while self.running:
            try:
                self.run_once()

                # 次回チェックまで待機（30秒）
                logger.debug("30秒待機します...")
                time.sleep(30)

            except KeyboardInterrupt:
                logger.info("キーボード割り込みを検出しました")
                break
            except Exception as e:
                logger.error(f"ワーカーでエラーが発生しました: {e}", exc_info=True)
                logger.info("60秒後に再試行します...")
                time.sleep(60)

        logger.info("ワーカーを停止しました")


def main():
    """メイン関数"""
    import argparse

    parser = argparse.ArgumentParser(description='YouTube Chat Collector Worker')
    parser.add_argument('--worker-id', help='ワーカーID（指定しない場合は自動生成）')
    parser.add_argument('--config', default='channels.yaml', help='設定ファイルのパス')
    parser.add_argument('--once', action='store_true', help='1回だけ実行して終了')

    args = parser.parse_args()

    # ロギング設定
    logging.basicConfig(
        level=getattr(logging, Config.LOG_LEVEL),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    # ワーカーの起動
    worker = CollectionWorker(worker_id=args.worker_id, config_path=args.config)

    if args.once:
        # 1回だけ実行
        worker.run_once()
    else:
        # 常駐実行
        worker.run()


if __name__ == '__main__':
    main()
