"""
Database restore script for restoring from pg_dump backups.

Usage:
    python scripts/restore_db.py --backup-file ./backups/db/backup_20260602_120000.sql.gz [--target-db postgresql://user:pass@host:5432/db]

Restores a compressed pg_dump backup to the specified target database.
"""
from __future__ import annotations

import argparse
import gzip
import os
import shutil
import subprocess
import sys
from pathlib import Path


def parse_args():
    parser = argparse.ArgumentParser(description="PostgreSQL database restore")
    parser.add_argument("--backup-file", type=str, required=True, help="Path to backup file (.sql or .sql.gz)")
    parser.add_argument("--target-db", type=str, default=None, help="Target database URL (defaults to DATABASE_URL env)")
    parser.add_argument("--drop-first", action="store_true", help="Drop existing objects before restore")
    parser.add_argument("--clean", action="store_true", help="Clean (drop) database objects before recreating them")
    parser.add_argument("--no-owner", action="store_true", default=True, help="Skip restoration of object ownership")
    parser.add_argument("--dry-run", action="store_true", help="Validate backup file without restoring")
    return parser.parse_args()


def parse_db_url(database_url: str) -> dict:
    from urllib.parse import urlparse

    parsed = urlparse(database_url)
    if not parsed.hostname:
        raise ValueError("Unable to parse database URL")

    return {
        "host": parsed.hostname,
        "port": parsed.port or 5432,
        "database": parsed.path.lstrip("/"),
        "user": parsed.username,
        "password": parsed.password,
    }


def decompress_backup(backup_path: str) -> str:
    if backup_path.endswith(".gz"):
        output_path = backup_path[:-3]
        with gzip.open(backup_path, "rb") as f_in:
            with open(output_path, "wb") as f_out:
                shutil.copyfileobj(f_in, f_out)
        return output_path
    return backup_path


def validate_backup(backup_path: str) -> bool:
    path = Path(backup_path)
    if not path.exists():
        print(f"Error: Backup file not found: {backup_path}")
        return False

    if path.suffix == ".gz":
        try:
            with gzip.open(backup_path, "rb") as f:
                f.read(1024)
            print(f"Backup file validated: {backup_path} ({path.stat().st_size / 1024 / 1024:.2f} MB compressed)")
            return True
        except Exception as e:
            print(f"Error: Invalid gzip file: {e}")
            return False
    else:
        print(f"Backup file validated: {backup_path} ({path.stat().st_size / 1024 / 1024:.2f} MB)")
        return True


def restore_backup(db_info: dict, backup_path: str, clean: bool, no_owner: bool) -> bool:
    env = os.environ.copy()
    if db_info["password"]:
        env["PGPASSWORD"] = db_info["password"]

    cmd = [
        "pg_restore",
        "-h", db_info["host"],
        "-p", str(db_info["port"]),
        "-U", db_info["user"] or "postgres",
        "-d", db_info["database"],
    ]

    if clean:
        cmd.append("--clean")
    if no_owner:
        cmd.append("--no-owner")
    cmd.extend(["--no-privileges", "--exit-on-error", "--verbose", backup_path])

    print(f"Restoring to: {db_info['database']}@{db_info['host']}:{db_info['port']}")
    print(f"Command: {' '.join(cmd)}")

    result = subprocess.run(cmd, env=env, capture_output=True, text=True)

    if result.returncode != 0:
        print(f"Restore failed: {result.stderr}")
        return False

    if result.stdout:
        print(result.stdout)

    return True


def run_restore(backup_file: str, target_db: str, clean: bool, no_owner: bool, dry_run: bool):
    if not validate_backup(backup_file):
        sys.exit(1)

    if dry_run:
        print("Dry run mode: backup validated, no restore performed")
        return

    db_info = parse_db_url(target_db)

    confirm = input(
        f"\nWARNING: This will restore data to '{db_info['database']}' on {db_info['host']}.\n"
        f"Existing data may be overwritten. Continue? [y/N]: "
    )
    if confirm.lower() not in ("y", "yes"):
        print("Restore cancelled")
        return

    decompressed_path = decompress_backup(backup_file)

    try:
        success = restore_backup(db_info, decompressed_path, clean, no_owner)
        if success:
            print("Restore completed successfully")
        else:
            print("Restore failed - check errors above")
            sys.exit(1)
    finally:
        if decompressed_path != backup_file and os.path.exists(decompressed_path):
            os.remove(decompressed_path)


def main():
    args = parse_args()
    target_db = args.target_db or os.environ.get("DATABASE_URL")
    if not target_db:
        print("Error: DATABASE_URL environment variable is not set and --target-db not provided")
        sys.exit(1)
    run_restore(
        backup_file=args.backup_file,
        target_db=target_db,
        clean=args.clean,
        no_owner=args.no_owner,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
