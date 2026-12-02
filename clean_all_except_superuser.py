#!/usr/bin/env python
"""
Delete ALL database data except superuser accounts.

Removes: candidate profiles, clinic profiles, vacancies, applications,
Google-authenticated (non-superuser) users, auth tokens for non-superusers,
admin log entries and all sessions.

Keeps: superuser accounts (is_superuser=1), their auth tokens, and Django
system tables (permissions, content types, migrations, groups).

Run: python clean_all_except_superuser.py
"""

import datetime
import shutil
import sqlite3
import sys
from pathlib import Path

DB_PATH = Path(__file__).parent / "db.sqlite3"


def backup_database(db_path: Path) -> Path:
    backup_dir = db_path.parent / "database_backups"
    backup_dir.mkdir(exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = backup_dir / f"db_backup_{stamp}.sqlite3"
    shutil.copy2(db_path, backup_path)
    print(f"Backup saved: {backup_path}")
    return backup_path


def main() -> None:
    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        sys.exit(1)

    backup_database(DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM accounts_user WHERE is_superuser = 1")
    superusers = cur.fetchone()[0]
    if superusers == 0:
        print("No superuser found - aborting to avoid an empty user table.")
        conn.close()
        sys.exit(1)

    print(f"Preserving {superusers} superuser account(s).")

    # Order respects foreign keys: children first.
    steps = [
        ("applications_application", "applications"),
        ("accounts_candidateprofile", "candidate profiles"),
        ("accounts_clinicprofile", "clinic profiles"),
        ("clinics_vacancy", "vacancies"),
        ("authtoken_token", "auth tokens (non-superuser)"),
        ("django_admin_log", "admin log"),
        ("django_session", "sessions"),
    ]

    try:
        cur.execute("BEGIN")
        for table, label in steps:
            if table == "authtoken_token":
                cur.execute(
                    "DELETE FROM authtoken_token "
                    "WHERE user_id NOT IN (SELECT id FROM accounts_user WHERE is_superuser = 1)"
                )
            else:
                cur.execute(f"DELETE FROM {table}")
            print(f"  cleared {label}: {cur.rowcount} row(s)")

        # Google-auth / regular users = everyone who is not a superuser.
        cur.execute("DELETE FROM accounts_user WHERE is_superuser = 0")
        print(f"  cleared non-superuser users: {cur.rowcount} row(s)")

        conn.commit()
    except Exception as exc:
        conn.rollback()
        print(f"Error: {exc}\nRolled back.")
        conn.close()
        sys.exit(1)

    print("\nFinal state:")
    for table in [
        "accounts_user",
        "accounts_candidateprofile",
        "accounts_clinicprofile",
        "clinics_vacancy",
        "applications_application",
        "authtoken_token",
        "django_session",
    ]:
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        print(f"  {table}: {cur.fetchone()[0]}")

    conn.close()
    print("\nDone. Only superuser data remains.")


if __name__ == "__main__":
    main()