#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
YouTube Chat Collector データ確認ツール

使い方:
  python view_data.py              # 統計情報を表示
  python view_data.py --sample     # サンプルデータも表示
  python view_data.py --all        # 全データを表示
  python view_data.py --export     # CSVにエクスポート
"""

import sys
import io
import argparse
from datetime import datetime
import csv
from pathlib import Path
import psycopg2
from config import Config

# Windows環境でのエンコーディング問題を回避
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')


def get_db_stats(database_url=None):
    """データベースの統計情報を取得"""
    database_url = database_url or Config.DATABASE_URL
    conn = psycopg2.connect(database_url)
    cursor = conn.cursor()

    # 配信情報
    cursor.execute("SELECT COUNT(*) FROM live_streams")
    stream_count = cursor.fetchone()[0]

    # チャット数
    cursor.execute("SELECT COUNT(*) FROM chat_messages")
    chat_count = cursor.fetchone()[0]

    # 削除イベント
    cursor.execute("SELECT COUNT(*) FROM message_deleted_events")
    deleted_count = cursor.fetchone()[0]

    # BANイベント
    cursor.execute("SELECT COUNT(*) FROM user_banned_events")
    banned_count = cursor.fetchone()[0]

    # ユニークユーザー数
    cursor.execute("SELECT COUNT(DISTINCT author_channel_id) FROM chat_messages")
    unique_users = cursor.fetchone()[0]

    # メンバーチャット数
    cursor.execute("SELECT COUNT(*) FROM chat_messages WHERE is_member = TRUE")
    member_chats = cursor.fetchone()[0]

    # スーパーチャット数
    cursor.execute("SELECT COUNT(*) FROM chat_messages WHERE super_chat_amount IS NOT NULL")
    superchat_count = cursor.fetchone()[0]

    # 配信情報の詳細
    cursor.execute("""
        SELECT video_id, channel_name, title, status, started_at, description
        FROM live_streams
        ORDER BY started_at DESC
    """)
    streams = cursor.fetchall()

    conn.close()

    return {
        'stream_count': stream_count,
        'chat_count': chat_count,
        'deleted_count': deleted_count,
        'banned_count': banned_count,
        'unique_users': unique_users,
        'member_chats': member_chats,
        'superchat_count': superchat_count,
        'streams': streams
    }


def display_stats(stats):
    """統計情報を表示"""
    print("\n" + "="*60)
    print("YouTube Chat Collector - データ統計")
    print("="*60)

    print(f"\n[配信数] {stats['stream_count']}")

    if stats['streams']:
        print("\n配信情報:")
        for stream in stats['streams']:
            video_id, channel_name, title, status, started_at, description = stream
            print(f"  - チャンネル: {channel_name}")
            print(f"    タイトル: {title}")
            print(f"    ステータス: {status}")
            print(f"    開始時刻: {started_at}")
            print(f"    Video ID: {video_id}")
            if description:
                # 概要欄は長いので最初の200文字だけ表示
                desc_preview = description[:200] + "..." if len(description) > 200 else description
                print(f"    概要欄: {desc_preview}")
            else:
                print(f"    概要欄: (未取得)")
            print()

    print(f"[総チャット数] {stats['chat_count']:,}")
    print(f"[ユニークユーザー数] {stats['unique_users']:,}")
    print(f"[メンバーチャット数] {stats['member_chats']:,}")
    print(f"[スーパーチャット数] {stats['superchat_count']:,}")
    print(f"[削除イベント数] {stats['deleted_count']:,}")
    print(f"[BANイベント数] {stats['banned_count']:,}")
    print()


def display_sample_data(database_url=None, limit=10):
    """サンプルデータを表示"""
    database_url = database_url or Config.DATABASE_URL
    conn = psycopg2.connect(database_url)
    cursor = conn.cursor()

    print("="*60)
    print("最新のチャットメッセージ（10件）")
    print("="*60)

    cursor.execute(f"""
        SELECT
            author_name,
            message_text,
            is_member,
            is_moderator,
            super_chat_amount,
            super_chat_currency,
            published_at
        FROM chat_messages
        ORDER BY published_at DESC
        LIMIT {limit}
    """)

    rows = cursor.fetchall()

    if len(rows) > 0:
        for row in rows:
            author_name, message_text, is_member, is_moderator, super_chat_amount, super_chat_currency, published_at = row
            print(f"\n[{published_at}] {author_name}", end="")
            if is_member:
                print(" [Member]", end="")
            if is_moderator:
                print(" [Moderator]", end="")
            if super_chat_amount:
                print(f" [SC: {super_chat_amount} {super_chat_currency}]", end="")
            print(f"\n  {message_text}")
    else:
        print("\nチャットデータがありません")

    print()
    conn.close()


def display_all_data(database_url=None):
    """全データを表示"""
    database_url = database_url or Config.DATABASE_URL
    conn = psycopg2.connect(database_url)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            author_name,
            message_text,
            is_member,
            is_moderator,
            super_chat_amount,
            published_at
        FROM chat_messages
        ORDER BY published_at ASC
    """)

    rows = cursor.fetchall()

    print("\n" + "="*60)
    print(f"全チャットメッセージ（{len(rows)}件）")
    print("="*60 + "\n")

    for row in rows:
        author_name, message_text, is_member, is_moderator, super_chat_amount, published_at = row
        print(f"[{published_at}] {author_name}", end="")
        if is_member:
            print(" [Member]", end="")
        if is_moderator:
            print(" [Moderator]", end="")
        if super_chat_amount:
            print(f" [SC: {super_chat_amount}]", end="")
        print(f"\n  {message_text}\n")

    conn.close()


def export_to_csv(database_url=None):
    """データをCSVにエクスポート"""
    database_url = database_url or Config.DATABASE_URL
    conn = psycopg2.connect(database_url)
    cursor = conn.cursor()
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    # チャットメッセージをエクスポート
    cursor.execute("SELECT * FROM chat_messages")
    rows = cursor.fetchall()
    if len(rows) > 0:
        output_file = f'chat_messages_{timestamp}.csv'
        columns = [description[0] for description in cursor.description]
        with open(output_file, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(columns)
            writer.writerows(rows)
        print(f"\n[OK] チャットデータを {output_file} にエクスポートしました")

    # 配信情報をエクスポート
    cursor.execute("SELECT * FROM live_streams")
    rows = cursor.fetchall()
    if len(rows) > 0:
        streams_file = f'live_streams_{timestamp}.csv'
        columns = [description[0] for description in cursor.description]
        with open(streams_file, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(columns)
            writer.writerows(rows)
        print(f"[OK] 配信情報を {streams_file} にエクスポートしました")

    # 削除イベントをエクスポート（データがあれば）
    cursor.execute("SELECT * FROM message_deleted_events")
    rows = cursor.fetchall()
    if len(rows) > 0:
        deleted_file = f'deleted_events_{timestamp}.csv'
        columns = [description[0] for description in cursor.description]
        with open(deleted_file, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(columns)
            writer.writerows(rows)
        print(f"[OK] 削除イベントを {deleted_file} にエクスポートしました")

    # BANイベントをエクスポート（データがあれば）
    cursor.execute("SELECT * FROM user_banned_events")
    rows = cursor.fetchall()
    if len(rows) > 0:
        banned_file = f'banned_events_{timestamp}.csv'
        columns = [description[0] for description in cursor.description]
        with open(banned_file, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(columns)
            writer.writerows(rows)
        print(f"[OK] BANイベントを {banned_file} にエクスポートしました")

    print()
    conn.close()


def main():
    parser = argparse.ArgumentParser(
        description='YouTube Chat Collector データ確認ツール',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用例:
  python view_data.py              # 統計情報を表示
  python view_data.py --sample     # サンプルデータも表示
  python view_data.py --all        # 全データを表示
  python view_data.py --export     # CSVにエクスポート
        """
    )

    parser.add_argument('--sample', '-s', action='store_true',
                        help='サンプルデータ（最新10件）を表示')
    parser.add_argument('--all', '-a', action='store_true',
                        help='全データを表示')
    parser.add_argument('--export', '-e', action='store_true',
                        help='データをCSVにエクスポート')

    args = parser.parse_args()

    # DATABASE_URLが設定されているか確認
    try:
        database_url = Config.DATABASE_URL
        if not database_url:
            print("\n[エラー] DATABASE_URLが設定されていません")
            print("  .envファイルでDATABASE_URLを設定してください")
            return
    except Exception as e:
        print(f"\n[エラー] 設定の読み込みに失敗しました: {e}")
        return

    # 統計情報は常に表示
    try:
        stats = get_db_stats(database_url)
        display_stats(stats)

        # オプションに応じて追加表示
        if args.sample:
            display_sample_data(database_url)

        if args.all:
            display_all_data(database_url)

        if args.export:
            export_to_csv(database_url)
    except psycopg2.OperationalError as e:
        print(f"\n[エラー] データベースに接続できません: {e}")
        print("  DATABASE_URLが正しいか確認してください")
        return
    except Exception as e:
        print(f"\n[エラー] 予期しないエラーが発生しました: {e}")
        return

    # オプションが何も指定されていない場合のヒント
    if not (args.sample or args.all or args.export):
        print("[ヒント]")
        print("  - サンプルデータを見る: python view_data.py --sample")
        print("  - 全データを見る: python view_data.py --all")
        print("  - CSVにエクスポート: python view_data.py --export")
        print()


if __name__ == '__main__':
    main()
