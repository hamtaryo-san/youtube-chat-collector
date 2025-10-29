#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
データベースリセットスクリプト - 全データを削除（テーブル構造は保持）

使い方:
  python reset_database.py
"""

import sys
import psycopg2
from config import Config


def reset_database(database_url=None):
    """データベースの全データを削除（テーブル構造は保持）"""

    database_url = database_url or Config.DATABASE_URL

    if not database_url:
        print("[エラー] DATABASE_URLが設定されていません")
        print("  .envファイルでDATABASE_URLを設定してください")
        return False

    # 確認プロンプト
    print("=" * 60)
    print("データベースリセット - 全データ削除")
    print("=" * 60)
    print(f"\nデータベース: {database_url}")
    print("\n以下のテーブルの全データが削除されます:")
    print("  - live_streams")
    print("  - chat_messages")
    print("  - message_deleted_events")
    print("  - user_banned_events")
    print("  - collection_status")
    print("  - collection_jobs")
    print("\n⚠️  この操作は取り消せません！")

    confirm = input("\n本当に実行しますか？ (yes/no): ")

    if confirm.lower() != 'yes':
        print("\n[キャンセル] リセットを中止しました")
        return False

    try:
        conn = psycopg2.connect(database_url)
        cursor = conn.cursor()

        # 各テーブルのデータ件数を確認
        print("\n" + "=" * 60)
        print("削除前のデータ件数:")
        print("=" * 60)

        tables = [
            'live_streams',
            'chat_messages',
            'message_deleted_events',
            'user_banned_events',
            'collection_status',
            'collection_jobs'
        ]

        counts = {}
        for table in tables:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            count = cursor.fetchone()[0]
            counts[table] = count
            print(f"  {table}: {count:,} 件")

        total = sum(counts.values())
        print(f"\n  合計: {total:,} 件")

        if total == 0:
            print("\n[情報] データが存在しないため、削除する必要はありません")
            conn.close()
            return True

        # 最終確認
        print("\n" + "=" * 60)
        final_confirm = input(f"{total:,} 件のデータを削除します。本当によろしいですか？ (yes/no): ")

        if final_confirm.lower() != 'yes':
            print("\n[キャンセル] リセットを中止しました")
            conn.close()
            return False

        # データ削除実行
        print("\n[実行中] データを削除しています...")

        # TRUNCATE で高速削除（テーブル構造は保持）
        # 依存関係を考慮して削除順序を指定
        delete_order = [
            'chat_messages',           # チャットメッセージ
            'message_deleted_events',  # 削除イベント
            'user_banned_events',      # Banイベント
            'collection_status',       # 収集ステータス
            'collection_jobs',         # 収集ジョブ
            'live_streams'             # 配信情報（最後）
        ]

        for table in delete_order:
            cursor.execute(f"TRUNCATE TABLE {table} RESTART IDENTITY CASCADE")
            print(f"  ✓ {table} を削除しました")

        conn.commit()

        # 削除後の確認
        print("\n" + "=" * 60)
        print("削除後のデータ件数:")
        print("=" * 60)

        for table in tables:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            count = cursor.fetchone()[0]
            print(f"  {table}: {count} 件")

        conn.close()

        print("\n[完了] データベースのリセットが完了しました")
        print("  テーブル構造は保持されています")
        return True

    except psycopg2.Error as e:
        print(f"\n[エラー] データベースエラー: {e}")
        return False
    except Exception as e:
        print(f"\n[エラー] 予期しないエラー: {e}")
        return False


if __name__ == '__main__':
    print("YouTube Chat Collector - データベースリセット")
    print()

    success = reset_database()

    if success:
        sys.exit(0)
    else:
        sys.exit(1)
