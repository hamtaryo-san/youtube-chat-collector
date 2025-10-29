# YouTube Chat Collector

YouTube Data API v3を使用したライブチャット収集システム。リアルタイムでチャットメッセージ、削除イベント、Banイベントを取得してローカルデータベースに保存します。

## 🔑 正規のAPIキーを使用

このプロジェクトは、**YouTube Data API v3と正規のAPIキー**を使用してデータを収集します。Google Cloud Consoleで取得したAPIキーを使用するため、YouTube利用規約に準拠した方法でデータにアクセスします。

## 特徴

- **公式YouTube Data API v3を使用** - 正規のAPIキーによる安定したデータ収集
- **リアルタイムチャット収集** - ライブ配信中のチャットをポーリングで取得
- **配信情報の自動保存** - タイトル、チャンネル名、**概要欄**を初回取得時に自動保存
- **モデレーションイベント検出** - Banされたユーザーの検出（永久Ban/一時Ban）
- **Holodex統合** - VTuber配信情報の自動取得（オプション）
- **SQLiteデータベース** - ローカルストレージで高速アクセス
- **quota節約設計** - 概要欄は初回のみ取得し、APIクォータを最小限に抑制
- **クラウド非依存** - GCP固有のコードは含まれておらず、ローカル環境で完全動作

## ⚠️ 現在の制限事項

### 重要な機能制限

1. **ライブ配信中のみデータ取得可能** - 配信終了後はチャットメッセージをAPIから取得できません
2. **APIクォータ制限** - デフォルトで1日10,000ユニット。大量の配信を同時収集する場合は注意が必要
3. **ポーリング間隔** - APIが返す`pollingIntervalMillis`に従う必要があります（通常5秒程度）

### 削除検知機能について

**現在動作する機能:**
- ✅ **ユーザーBan検知**: `userBannedEvent` による永久Ban・タイムアウトの検知が動作します
  - BanされたユーザーのチャンネルID、ユーザー名、Ban種別（永久/一時）、Ban期間を記録
  - データベースの `user_banned_events` テーブルに保存

**現在動作しない機能:**
- ❌ **個別メッセージ削除検知**: `messageDeletedEvent` による個別メッセージの削除検知は未実装です
  - モデレーターがメッセージを削除しても、削除イベントは記録されません
  - データベースの `message_deleted_events` テーブルは存在しますが、データは保存されません

**今後の実装予定:**
- 📋 個別メッセージの削除検知（messageDeletedEvent）
- 📋 ユーザー自身による削除検知（messageRetractedEvent）
- 📋 削除された墓標の検知（tombstone）
- 📋 モデレーター情報の記録

これらの機能は技術的に実装可能で、YouTube Data APIがサポートしていますが、現在のバージョンでは含まれていません。

## システム要件

- Python 3.8以上
- SQLite3（Python標準搭載）
- YouTube Data API v3 キー
- （オプション）Holodex APIキー

## セットアップ手順

### 1. 必要な環境

- Python 3.8以上
- YouTube Data API v3のAPIキー
- （オプション）Holodex APIキー

### 2. YouTube Data API キーの取得

1. [Google Cloud Console](https://console.cloud.google.com/)にアクセス
2. 新しいプロジェクトを作成
3. 「APIとサービス」→「ライブラリ」から「YouTube Data API v3」を有効化
4. 「認証情報」→「認証情報を作成」→「APIキー」を選択
5. 生成されたAPIキーをコピー

### 3. Holodex APIキーの取得（オプション）

1. [Holodex](https://holodex.net/)にアクセス
2. ユーザー設定からAPIキーを取得

### 4. インストール

```bash
# リポジトリのクローン
git clone https://github.com/YOUR_USERNAME/youtube-chat-collector.git
cd youtube-chat-collector

# 仮想環境の作成（推奨）
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 依存関係のインストール
pip install -r requirements.txt
```

### 5. 環境変数の設定

`.env.example`をコピーして`.env`ファイルを作成：

```bash
cp .env.example .env
```

`.env`ファイルを編集してAPIキーを設定：

```env
YOUTUBE_API_KEY=your_youtube_api_key_here
HOLODEX_API_KEY=your_holodex_api_key_here  # オプション
DATABASE_URL=sqlite:///youtube_chats.db
LOG_LEVEL=INFO
```

### 6. チャンネル設定

`channels.yaml.example`をコピーして`channels.yaml`を作成：

```bash
cp channels.yaml.example channels.yaml
```

`channels.yaml`を編集して監視対象チャンネルを追加：

```yaml
channels:
  - channel_id: "UCxxxxxxxxxxxxxxxxxxxxxx"
    name: "Your Favorite VTuber"
```

### 7. データベースの初期化

```bash
python models.py
```

## 使い方

### 2つの使用モード

YouTube Chat Collectorは2つの使用モードをサポートしています：

1. **手動モード**: 特定の配信を指定して収集
2. **自動モード（常駐型）**: チャンネルリストを監視して自動収集

### 基本的な使用方法（手動モード）

#### 1. 特定の動画IDからチャットを収集

```bash
python collector.py --video-id VIDEO_ID
```

例：
```bash
python collector.py --video-id dQw4w9WgXcQ
```

#### 2. Holodexから組織のライブ配信を自動収集

```bash
python collector.py --holodex-org Hololive
```

#### 3. 特定のチャンネルの配信を収集

```bash
python collector.py --holodex-channel CHANNEL_ID
```

#### 4. 最大ポーリング回数を指定

```bash
python collector.py --video-id VIDEO_ID --max-iterations 100
```

#### 5. 統計情報の表示

```bash
python collector.py --stats VIDEO_ID
```

### 自動収集モード（常駐型システム）

#### 概要

常駐型システムは、配信を自動監視して収集します：

```
┌──────────────┐
│ channels.yaml│ 設定ファイル
└──────┬───────┘
       │
       ▼
┌──────────────┐     30分ごと
│  Scheduler   │ ───────────> YouTube API / Holodex API
│   プロセス    │              配信情報取得
└──────┬───────┘
       │ ジョブをDBに追加
       ▼
┌──────────────┐
│  SQLite DB   │ jobs テーブル
│ (ジョブキュー) │
└──────┬───────┘
       │ ジョブを取得
       ▼
┌──────────────┐
│   Worker     │ ───────> チャット収集
│  プロセス     │
└──────────────┘
```

#### デーモンの起動

**シンプルな起動（ワーカー1個）:**
```bash
python daemon.py
```

**ワーカー数を指定:**
```bash
python daemon.py --workers 3
```

**バックグラウンドで起動:**
```bash
# Linuxの場合
nohup python daemon.py > daemon.log 2>&1 &

# または screen/tmux を使用
screen -S collector
python daemon.py
# Ctrl+A, D でデタッチ
```

#### 動作確認

**ログの確認:**
```bash
tail -f collector_daemon.log
```

**ジョブの確認:**
```bash
python view_data.py
```

SQLiteで直接確認：
```bash
sqlite3 youtube_chats.db "SELECT * FROM collection_jobs ORDER BY created_at DESC LIMIT 5;"
```

#### 個別コンポーネントの実行

デーモンを使わず、個別にコンポーネントを起動することもできます：

**スケジューラーのみ実行:**
```bash
# 1回だけ実行
python scheduler.py --once

# 常駐実行
python scheduler.py
```

**ワーカーのみ実行:**
```bash
# 1回だけ実行
python worker.py --once

# 常駐実行
python worker.py --worker-id worker-1
```

### データの確認

収集したデータをコマンド一発で確認できる専用ツール `view_data.py` が用意されています。

#### 基本的な統計情報の表示

```bash
python view_data.py
```

出力例：
```
============================================================
YouTube Chat Collector - データ統計
============================================================

[配信数] 1

配信情報:
  - チャンネル: Example VTuber
    タイトル: ゲーム配信タイトル
    ステータス: live
    開始時刻: 2025-10-29 14:04:45
    Video ID: xxxxxxxxxxxxx

[総チャット数] 125
[ユニークユーザー数] 38
[メンバーチャット数] 50
[スーパーチャット数] 1
[削除イベント数] 0
[BANイベント数] 2  ← userBannedEventで検知
```

#### CSVファイルへのエクスポート

```bash
python view_data.py --export
```

エクスポートされるファイル：
- `chat_messages_YYYYMMDD_HHMMSS.csv` - チャットメッセージ
- `live_streams_YYYYMMDD_HHMMSS.csv` - 配信情報
- `banned_events_YYYYMMDD_HHMMSS.csv` - BANイベント（データがある場合）

## データベーススキーマ

### 主要テーブル

1. **live_streams** - ライブ配信情報
   - `video_id` (主キー) - YouTube動画ID
   - `channel_id` - チャンネルID
   - `channel_name` - チャンネル名
   - `title` - 配信タイトル
   - `description` - 配信の概要欄（初回取得時のみ保存）
   - `live_chat_id` - ライブチャットID
   - `status` - 配信ステータス (live, upcoming, ended)
   - `started_at` / `ended_at` - 配信開始・終了時刻

2. **chat_messages** - チャットメッセージ
   - `id` - メッセージID
   - `video_id` - 動画ID
   - `author_channel_id` - 投稿者チャンネルID
   - `author_name` - 投稿者名
   - `message_text` - メッセージ本文
   - `published_at` - 投稿時刻
   - `is_moderator` / `is_verified` / `is_member` - 各種フラグ

3. **user_banned_events** - ユーザーBanイベント（✅ 動作中）
   - `banned_user_channel_id` - BanされたユーザーのチャンネルID
   - `banned_user_name` - Banされたユーザー名
   - `ban_type` - Ban種別（permanent, temporary）
   - `ban_duration_seconds` - Ban期間（秒）
   - `banned_at` - Ban時刻

4. **message_deleted_events** - メッセージ削除イベント（❌ 未実装）
   - テーブルは存在しますが、現在データは保存されません

5. **collection_status** - 収集ステータス管理
   - `video_id` - 動画ID
   - `next_page_token` - 次のページトークン
   - `polling_interval_ms` - ポーリング間隔

6. **collection_jobs** - 収集ジョブキュー（自動モード用）
   - `video_id` - 動画ID
   - `status` - ジョブステータス (pending, running, completed, failed)
   - `scheduled_start_time` - 予定開始時刻
   - `worker_id` - 処理中のワーカーID

## トラブルシューティング

### APIクォータ制限エラー

```
google.api_core.exceptions.ResourceExhausted: 403 The request cannot be completed because you have exceeded your quota.
```

**解決策：**
- Google Cloud Consoleでクォータを確認
- 必要に応じてクォータ増加をリクエスト（`API_DOCUMENTATION_FOR_QUOTA_REQUEST.md` 参照）
- 収集する配信数を減らす
- スケジューラーの `interval_minutes` を長くする（例: 60分）

### ライブチャットIDが見つからない

```
ERROR: ライブチャットIDが見つかりません
```

**原因：**
- 配信がまだ開始していない
- 配信が既に終了している
- チャットが無効化されている

**解決策：**
- 配信の状態を確認
- ライブ配信中の動画IDを指定

### データベース接続エラー

```
sqlalchemy.exc.OperationalError: unable to open database file
```

**解決策：**
- データベースファイルのパスを確認
- 書き込み権限があるか確認
- `.env`ファイルの`DATABASE_URL`設定を確認

## 開発とカスタマイズ

### ファイル構成

```
youtube-chat-collector/
├── collector.py                  # メインコレクターロジック
├── youtube_client.py             # YouTube Data APIクライアント
├── holodex_client.py             # Holodex APIクライアント
├── database.py                   # データベース操作
├── models.py                     # データモデル定義
├── config.py                     # 設定管理
├── view_data.py                  # データ確認・エクスポートツール
│
├── scheduler.py                  # スケジューラー（配信情報の定期取得）
├── worker.py                     # ワーカー（チャット収集実行）
├── daemon.py                     # デーモン（統合管理）
├── config_loader.py              # YAML設定ファイル読み込み
├── channels.yaml                 # チャンネル監視設定
├── channels.yaml.example         # 設定ファイルのサンプル
│
├── requirements.txt              # 依存関係（SQLiteのみ）
├── .env.example                  # 環境変数テンプレート
├── .gitignore                    # Git除外設定
├── LICENSE                       # MITライセンス
└── README.md                     # このファイル
```

### カスタムイベントハンドラの追加

```python
class CustomChatCollector(ChatCollector):
    def _save_messages(self, session, video_id, result):
        super()._save_messages(session, video_id, result)

        # カスタム処理を追加
        for message in result.get('messages', []):
            if 'spam_keyword' in message.get('message_text', ''):
                # スパム検出ロジック
                pass
```

### データベースの拡張

PostgreSQLへの切り替えも可能です：

```bash
# .env
DATABASE_URL=postgresql://user:password@localhost/youtube_chats

# PostgreSQL用パッケージのインストール
pip install psycopg2-binary
```

## ライセンス

このプロジェクトはMITライセンスの下で公開されています。

## 関連リンク

- [YouTube Data API v3 公式ドキュメント](https://developers.google.com/youtube/v3)
- [Holodex API ドキュメント](https://holodex.stoplight.io/)
