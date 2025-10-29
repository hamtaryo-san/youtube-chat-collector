"""
データモデル定義 - SQLAlchemyを使用したデータベーススキーマ
"""
from datetime import datetime
from sqlalchemy import Column, String, Integer, DateTime, Boolean, Text, Index, create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

Base = declarative_base()


class LiveStream(Base):
    """ライブ配信情報テーブル"""
    __tablename__ = 'live_streams'

    video_id = Column(String(50), primary_key=True, comment='YouTube動画ID')
    channel_id = Column(String(50), nullable=False, comment='チャンネルID')
    channel_name = Column(String(200), comment='チャンネル名')
    title = Column(String(500), comment='配信タイトル')
    description = Column(Text, comment='配信の概要欄')
    live_chat_id = Column(String(100), comment='ライブチャットID')
    status = Column(String(20), comment='配信ステータス (live, upcoming, ended)')
    started_at = Column(DateTime, comment='配信開始時刻')
    ended_at = Column(DateTime, comment='配信終了時刻')
    created_at = Column(DateTime, default=datetime.utcnow, comment='レコード作成時刻')
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment='レコード更新時刻')

    __table_args__ = (
        Index('idx_live_streams_channel_id', 'channel_id'),
        Index('idx_live_streams_status', 'status'),
        Index('idx_live_streams_started_at', 'started_at'),
    )


class ChatMessage(Base):
    """チャットメッセージテーブル"""
    __tablename__ = 'chat_messages'

    id = Column(String(100), primary_key=True, comment='チャットメッセージID')
    video_id = Column(String(50), nullable=False, comment='動画ID')
    live_chat_id = Column(String(100), nullable=False, comment='ライブチャットID')
    author_channel_id = Column(String(50), comment='投稿者チャンネルID')
    author_name = Column(String(200), comment='投稿者名')
    author_image_url = Column(String(500), comment='投稿者プロフィール画像URL')
    message_type = Column(String(50), comment='メッセージタイプ (textMessageEvent, superChatEvent等)')
    message_text = Column(Text, comment='メッセージ本文')
    super_chat_amount = Column(Integer, comment='スーパーチャット金額（マイクロ単位）')
    super_chat_currency = Column(String(10), comment='スーパーチャット通貨コード')
    published_at = Column(DateTime, comment='投稿時刻')
    is_moderator = Column(Boolean, default=False, comment='モデレーターかどうか')
    is_verified = Column(Boolean, default=False, comment='認証済みバッジがあるか')
    is_member = Column(Boolean, default=False, comment='メンバーかどうか')
    created_at = Column(DateTime, default=datetime.utcnow, comment='レコード作成時刻')

    __table_args__ = (
        Index('idx_video_id', 'video_id'),
        Index('idx_live_chat_id', 'live_chat_id'),
        Index('idx_author_channel_id', 'author_channel_id'),
        Index('idx_published_at', 'published_at'),
        Index('idx_message_type', 'message_type'),
    )


class MessageDeletedEvent(Base):
    """メッセージ削除イベントテーブル"""
    __tablename__ = 'message_deleted_events'

    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(String(50), nullable=False, comment='動画ID')
    live_chat_id = Column(String(100), nullable=False, comment='ライブチャットID')
    deleted_message_id = Column(String(100), nullable=False, comment='削除されたメッセージID')
    moderator_channel_id = Column(String(50), comment='削除を実行したモデレーターのチャンネルID')
    moderator_name = Column(String(200), comment='削除を実行したモデレーター名')
    deleted_at = Column(DateTime, comment='削除時刻')
    created_at = Column(DateTime, default=datetime.utcnow, comment='レコード作成時刻')

    __table_args__ = (
        Index('idx_deleted_message_id', 'deleted_message_id'),
        Index('idx_video_id_deleted', 'video_id'),
        Index('idx_live_chat_id_deleted', 'live_chat_id'),
        Index('idx_deleted_at', 'deleted_at'),
    )


class UserBannedEvent(Base):
    """ユーザーBanイベントテーブル"""
    __tablename__ = 'user_banned_events'

    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(String(50), nullable=False, comment='動画ID')
    live_chat_id = Column(String(100), nullable=False, comment='ライブチャットID')
    banned_user_channel_id = Column(String(50), nullable=False, comment='Banされたユーザーのチャンネル ID')
    banned_user_name = Column(String(200), comment='Banされたユーザー名')
    banned_user_image_url = Column(String(500), comment='Banされたユーザーのプロフィール画像URL')
    ban_type = Column(String(20), comment='Banタイプ (permanent, temporary)')
    ban_duration_seconds = Column(Integer, comment='Ban期間（秒）- temporaryの場合のみ')
    moderator_channel_id = Column(String(50), comment='Banを実行したモデレーターのチャンネルID')
    moderator_name = Column(String(200), comment='Banを実行したモデレーター名')
    banned_at = Column(DateTime, comment='Ban時刻')
    created_at = Column(DateTime, default=datetime.utcnow, comment='レコード作成時刻')

    __table_args__ = (
        Index('idx_banned_user_channel_id', 'banned_user_channel_id'),
        Index('idx_video_id_banned', 'video_id'),
        Index('idx_live_chat_id_banned', 'live_chat_id'),
        Index('idx_ban_type', 'ban_type'),
        Index('idx_banned_at', 'banned_at'),
    )


class CollectionStatus(Base):
    """収集ステータステーブル - ポーリング状態の管理"""
    __tablename__ = 'collection_status'

    video_id = Column(String(50), primary_key=True, comment='動画ID')
    live_chat_id = Column(String(100), nullable=False, comment='ライブチャットID')
    next_page_token = Column(String(500), comment='次のページトークン')
    polling_interval_ms = Column(Integer, comment='ポーリング間隔（ミリ秒）')
    last_polled_at = Column(DateTime, comment='最後のポーリング時刻')
    is_active = Column(Boolean, default=True, comment='収集が有効かどうか')
    error_count = Column(Integer, default=0, comment='連続エラー回数')
    last_error = Column(Text, comment='最後のエラーメッセージ')
    created_at = Column(DateTime, default=datetime.utcnow, comment='レコード作成時刻')
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment='レコード更新時刻')

    __table_args__ = (
        Index('idx_is_active', 'is_active'),
        Index('idx_last_polled_at', 'last_polled_at'),
    )


class CollectionJob(Base):
    """収集ジョブテーブル - 自動収集システムのジョブキュー"""
    __tablename__ = 'collection_jobs'

    id = Column(Integer, primary_key=True, autoincrement=True, comment='ジョブID')
    video_id = Column(String(50), nullable=False, unique=True, comment='YouTube動画ID')
    channel_id = Column(String(50), nullable=False, comment='チャンネルID')
    channel_name = Column(String(200), comment='チャンネル名')
    title = Column(String(500), comment='配信タイトル')
    scheduled_start_time = Column(DateTime, comment='配信予定開始時刻')
    actual_start_time = Column(DateTime, comment='実際の開始時刻')
    status = Column(String(20), default='pending', comment='ジョブステータス (pending, running, completed, failed, cancelled)')
    priority = Column(Integer, default=0, comment='優先度（大きいほど優先）')
    worker_id = Column(String(100), comment='処理中のワーカーID')
    error_message = Column(Text, comment='エラーメッセージ')
    retry_count = Column(Integer, default=0, comment='リトライ回数')
    max_retries = Column(Integer, default=3, comment='最大リトライ回数')
    created_at = Column(DateTime, default=datetime.utcnow, comment='ジョブ作成時刻')
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment='ジョブ更新時刻')
    started_at = Column(DateTime, comment='収集開始時刻')
    completed_at = Column(DateTime, comment='収集完了時刻')

    __table_args__ = (
        Index('idx_collection_jobs_status', 'status'),
        Index('idx_collection_jobs_scheduled_start_time', 'scheduled_start_time'),
        Index('idx_collection_jobs_channel_id', 'channel_id'),
        Index('idx_collection_jobs_priority_status', 'priority', 'status'),
    )


def init_database(database_url: str):
    """データベースの初期化"""
    engine = create_engine(database_url, echo=False)
    Base.metadata.create_all(engine, checkfirst=True)
    return engine


def get_session(engine):
    """セッションの取得"""
    Session = sessionmaker(bind=engine)
    return Session()


if __name__ == '__main__':
    # テスト用: データベースの初期化
    from config import Config
    engine = init_database(Config.DATABASE_URL)
    print(f"データベースが初期化されました: {Config.DATABASE_URL}")
    print("作成されたテーブル:")
    for table_name in Base.metadata.tables.keys():
        print(f"  - {table_name}")
