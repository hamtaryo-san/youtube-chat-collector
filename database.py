"""
データベース操作モジュール - CRUD操作とヘルパー関数
"""
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from models import (
    LiveStream, ChatMessage, MessageDeletedEvent,
    UserBannedEvent, CollectionStatus, CollectionJob, init_database, get_session
)

logger = logging.getLogger(__name__)


class DatabaseManager:
    """データベース操作マネージャー"""

    def __init__(self, database_url: str):
        self.engine = init_database(database_url)
        logger.info(f"データベースに接続しました: {database_url}")

    def get_session(self) -> Session:
        """新しいセッションを取得"""
        return get_session(self.engine)

    # LiveStream操作
    def save_live_stream(self, session: Session, video_data: Dict[str, Any]) -> LiveStream:
        """ライブ配信情報を保存"""
        stream = session.query(LiveStream).filter_by(video_id=video_data['video_id']).first()

        if stream:
            # 既存レコードを更新
            for key, value in video_data.items():
                setattr(stream, key, value)
            stream.updated_at = datetime.utcnow()
            logger.debug(f"ライブ配信情報を更新: {video_data['video_id']}")
        else:
            # 新規レコードを作成
            stream = LiveStream(**video_data)
            session.add(stream)
            logger.info(f"新しいライブ配信を登録: {video_data['video_id']}")

        session.commit()
        return stream

    def get_live_stream(self, session: Session, video_id: str) -> Optional[LiveStream]:
        """ライブ配信情報を取得"""
        return session.query(LiveStream).filter_by(video_id=video_id).first()

    # ChatMessage操作
    def save_chat_message(self, session: Session, message_data: Dict[str, Any]) -> ChatMessage:
        """チャットメッセージを保存（重複チェック付き）"""
        existing = session.query(ChatMessage).filter_by(id=message_data['id']).first()

        if existing:
            logger.debug(f"メッセージは既に保存済み: {message_data['id']}")
            return existing

        message = ChatMessage(**message_data)
        session.add(message)
        logger.debug(f"新しいメッセージを保存: {message_data['id']}")
        return message

    def bulk_save_chat_messages(self, session: Session, messages_data: List[Dict[str, Any]]) -> int:
        """複数のチャットメッセージを一括保存"""
        if not messages_data:
            return 0

        # 既存のIDを取得
        message_ids = [msg['id'] for msg in messages_data]
        existing_ids = {
            m.id for m in session.query(ChatMessage.id).filter(ChatMessage.id.in_(message_ids)).all()
        }

        # 新規メッセージのみを追加
        new_messages = [
            ChatMessage(**msg_data)
            for msg_data in messages_data
            if msg_data['id'] not in existing_ids
        ]

        if new_messages:
            session.bulk_save_objects(new_messages)
            session.commit()
            logger.info(f"{len(new_messages)}件のメッセージを保存しました")

        return len(new_messages)

    # MessageDeletedEvent操作
    def save_deleted_event(self, session: Session, event_data: Dict[str, Any]) -> MessageDeletedEvent:
        """メッセージ削除イベントを保存"""
        # 重複チェック（同じメッセージIDの削除イベントは1回のみ）
        existing = session.query(MessageDeletedEvent).filter_by(
            deleted_message_id=event_data['deleted_message_id']
        ).first()

        if existing:
            logger.debug(f"削除イベントは既に記録済み: {event_data['deleted_message_id']}")
            return existing

        event = MessageDeletedEvent(**event_data)
        session.add(event)
        session.commit()
        logger.info(f"メッセージ削除イベントを記録: {event_data['deleted_message_id']}")
        return event

    # UserBannedEvent操作
    def save_banned_event(self, session: Session, event_data: Dict[str, Any]) -> UserBannedEvent:
        """ユーザーBanイベントを保存"""
        event = UserBannedEvent(**event_data)
        session.add(event)
        session.commit()
        logger.info(f"ユーザーBanイベントを記録: {event_data['banned_user_channel_id']}")
        return event

    # CollectionStatus操作
    def get_collection_status(self, session: Session, video_id: str) -> Optional[CollectionStatus]:
        """収集ステータスを取得"""
        return session.query(CollectionStatus).filter_by(video_id=video_id).first()

    def update_collection_status(
        self,
        session: Session,
        video_id: str,
        live_chat_id: str,
        next_page_token: Optional[str] = None,
        polling_interval_ms: Optional[int] = None,
        error: Optional[str] = None
    ) -> CollectionStatus:
        """収集ステータスを更新"""
        status = self.get_collection_status(session, video_id)

        if status:
            status.next_page_token = next_page_token
            if polling_interval_ms is not None:
                status.polling_interval_ms = polling_interval_ms
            status.last_polled_at = datetime.utcnow()
            status.updated_at = datetime.utcnow()

            if error:
                status.error_count += 1
                status.last_error = error
                logger.warning(f"収集エラー (video_id: {video_id}): {error}")
            else:
                status.error_count = 0
                status.last_error = None
        else:
            status = CollectionStatus(
                video_id=video_id,
                live_chat_id=live_chat_id,
                next_page_token=next_page_token,
                polling_interval_ms=polling_interval_ms,
                last_polled_at=datetime.utcnow()
            )
            session.add(status)

        session.commit()
        return status

    def deactivate_collection(self, session: Session, video_id: str):
        """収集を無効化"""
        status = self.get_collection_status(session, video_id)
        if status:
            status.is_active = False
            status.updated_at = datetime.utcnow()
            session.commit()
            logger.info(f"収集を無効化しました: {video_id}")

    # 統計・分析用クエリ
    def get_message_count_by_video(self, session: Session, video_id: str) -> int:
        """動画別のメッセージ数を取得"""
        return session.query(ChatMessage).filter_by(video_id=video_id).count()

    def get_deleted_messages_by_video(self, session: Session, video_id: str) -> List[MessageDeletedEvent]:
        """動画別の削除イベントを取得"""
        return session.query(MessageDeletedEvent).filter_by(video_id=video_id).all()

    def get_banned_users_by_video(self, session: Session, video_id: str) -> List[UserBannedEvent]:
        """動画別のBanイベントを取得"""
        return session.query(UserBannedEvent).filter_by(video_id=video_id).all()

    # CollectionJob操作
    def create_job(self, session: Session, job_data: Dict[str, Any]) -> CollectionJob:
        """新しい収集ジョブを作成"""
        # 既存のジョブをチェック
        existing = session.query(CollectionJob).filter_by(video_id=job_data['video_id']).first()
        if existing:
            logger.debug(f"ジョブは既に存在します: {job_data['video_id']}")
            return existing

        job = CollectionJob(**job_data)
        session.add(job)
        session.commit()
        logger.info(f"新しいジョブを作成: {job_data['video_id']} - {job_data.get('title', 'Unknown')}")
        return job

    def get_pending_jobs(self, session: Session, limit: int = 10) -> List[CollectionJob]:
        """pending状態のジョブを取得（優先度順・ロック付き）"""
        return session.query(CollectionJob).filter_by(status='pending').order_by(
            CollectionJob.priority.desc(),
            CollectionJob.scheduled_start_time.asc()
        ).limit(limit).with_for_update(skip_locked=True).all()

    def get_job_by_video_id(self, session: Session, video_id: str) -> Optional[CollectionJob]:
        """video_idでジョブを取得"""
        return session.query(CollectionJob).filter_by(video_id=video_id).first()

    def update_job_status(
        self,
        session: Session,
        job_id: int,
        status: str,
        worker_id: Optional[str] = None,
        error_message: Optional[str] = None
    ) -> Optional[CollectionJob]:
        """ジョブステータスを更新"""
        job = session.query(CollectionJob).filter_by(id=job_id).first()
        if not job:
            logger.warning(f"ジョブが見つかりません: {job_id}")
            return None

        job.status = status
        job.updated_at = datetime.utcnow()

        if worker_id:
            job.worker_id = worker_id

        if status == 'running':
            job.started_at = datetime.utcnow()
        elif status == 'completed':
            job.completed_at = datetime.utcnow()
        elif status == 'failed':
            job.retry_count += 1
            if error_message:
                job.error_message = error_message

        session.commit()
        logger.info(f"ジョブステータスを更新: {job_id} -> {status}")
        return job

    def get_active_jobs(self, session: Session) -> List[CollectionJob]:
        """実行中のジョブを取得"""
        return session.query(CollectionJob).filter_by(status='running').all()

    def cleanup_stale_jobs(self, session: Session, timeout_minutes: int = 60):
        """タイムアウトしたジョブをクリーンアップ"""
        from datetime import timedelta
        timeout_time = datetime.utcnow() - timedelta(minutes=timeout_minutes)

        stale_jobs = session.query(CollectionJob).filter(
            CollectionJob.status == 'running',
            CollectionJob.started_at < timeout_time
        ).all()

        for job in stale_jobs:
            logger.warning(f"タイムアウトしたジョブを検出: {job.video_id}")
            job.status = 'failed'
            job.error_message = f'Timeout after {timeout_minutes} minutes'
            job.updated_at = datetime.utcnow()

        if stale_jobs:
            session.commit()
            logger.info(f"{len(stale_jobs)}件のタイムアウトジョブをクリーンアップしました")


if __name__ == '__main__':
    # テスト用
    from config import Config
    logging.basicConfig(level=logging.INFO)

    db_manager = DatabaseManager(Config.DATABASE_URL)
    print("DatabaseManagerのテストが完了しました")
