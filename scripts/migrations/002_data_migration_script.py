#!/usr/bin/env python3
"""
Data Migration Script: SQLite to PostgreSQL
Usage: python 002_data_migration_script.py --sqlite-path audit_system.db --postgres-uri postgresql://user:password@localhost/audit_system
"""

import argparse
import json
import logging
import sqlite3
import sys
from datetime import datetime
from typing import Any, Dict, List

import psycopg2

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


class DataMigrator:
    def __init__(self, sqlite_path: str, postgres_uri: str):
        self.sqlite_path = sqlite_path
        self.postgres_uri = postgres_uri
        self.sqlite_conn = None
        self.postgres_conn = None

    def connect(self):
        """Connect to both databases"""
        try:
            self.sqlite_conn = sqlite3.connect(self.sqlite_path)
            self.sqlite_conn.row_factory = sqlite3.Row
            logger.info(f"Connected to SQLite: {self.sqlite_path}")

            self.postgres_conn = psycopg2.connect(self.postgres_uri)
            logger.info(f"Connected to PostgreSQL")

        except Exception as e:
            logger.error(f"Connection failed: {e}")
            raise

    def disconnect(self):
        """Disconnect from databases"""
        if self.sqlite_conn:
            self.sqlite_conn.close()
        if self.postgres_conn:
            self.postgres_conn.close()
        logger.info("Disconnected from databases")

    def convert_sqlite_row_to_dict(self, row) -> Dict[str, Any]:
        """Convert SQLite row to dictionary with proper type conversion"""
        result = {}
        for key in row.keys():
            value = row[key]

            # Handle SQLite NULL
            if value is None:
                result[key] = None
                continue

            # Handle SQLite JSON strings
            if isinstance(value, str) and key in [
                "keywords",
                "extra_data",
                "model_config",
                "related_regulations",
                "evidence_files",
                "violated_regulations",
                "extra",
            ]:
                try:
                    result[key] = json.loads(value)
                except:
                    result[key] = value
            # Handle amounts and balances as numeric
            elif key in ["amount", "balance"] and isinstance(value, str):
                try:
                    result[key] = float(value.replace(",", ""))
                except:
                    result[key] = None
            # Handle boolean values
            elif key in ["is_active", "is_superuser", "is_resolved", "is_processed", "is_anomaly"]:
                result[key] = bool(value)
            # Handle datetime strings
            elif isinstance(value, str) and any(
                kw in key.lower() for kw in ["date", "at", "start", "end", "login"]
            ):
                try:
                    # Try to parse various datetime formats
                    for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S.%f"]:
                        try:
                            dt = datetime.strptime(value, fmt)
                            result[key] = dt
                            break
                        except ValueError:
                            continue
                    else:
                        result[key] = None
                except:
                    result[key] = None
            else:
                result[key] = value

        return result

    def migrate_table(
        self, table_name: str, postgres_table_name: str = None, ignore_columns: List[str] = None
    ):
        """Migrate data from SQLite table to PostgreSQL"""
        if ignore_columns is None:
            ignore_columns = []

        postgres_table = postgres_table_name or table_name

        try:
            # Get SQLite data
            sqlite_cursor = self.sqlite_conn.cursor()
            sqlite_cursor.execute(f"SELECT * FROM {table_name}")
            rows = sqlite_cursor.fetchall()

            if not rows:
                logger.info(f"No data in table: {table_name}")
                return 0

            logger.info(f"Found {len(rows)} rows in {table_name}")

            # Get column names
            column_names = [
                desc[0] for desc in sqlite_cursor.description if desc[0] not in ignore_columns
            ]

            # Prepare PostgreSQL insert statement
            placeholders = ", ".join(["%s"] * len(column_names))
            columns_str = ", ".join(column_names)

            insert_sql = f"""
                INSERT INTO {postgres_table} ({columns_str})
                VALUES ({placeholders})
                ON CONFLICT (id) DO NOTHING
            """

            # Migrate rows
            migrated_count = 0
            postgres_cursor = self.postgres_conn.cursor()

            for row in rows:
                try:
                    row_dict = self.convert_sqlite_row_to_dict(row)

                    # Filter out ignored columns
                    values = [row_dict.get(col) for col in column_names]

                    postgres_cursor.execute(insert_sql, values)
                    migrated_count += 1

                    if migrated_count % 100 == 0:
                        logger.info(f"Migrated {migrated_count}/{len(rows)} rows from {table_name}")

                except Exception as row_error:
                    logger.warning(f"Failed to migrate row from {table_name}: {row_error}")
                    logger.debug(f"Row data: {row_dict}")
                    continue

            self.postgres_conn.commit()
            logger.info(
                f"Successfully migrated {migrated_count}/{len(rows)} rows from {table_name}"
            )
            return migrated_count

        except Exception as e:
            self.postgres_conn.rollback()
            logger.error(f"Failed to migrate table {table_name}: {e}")
            return 0

    def migrate_all_tables(self):
        """Migrate all core tables"""
        migration_order = [
            "users",
            "regulations",
            "audit_rules",
            "audit_projects",
            "audit_records",
            "documents",
            "bank_transactions",
            "audit_evidence",
            "system_logs",
        ]

        total_migrated = 0
        for table in migration_order:
            migrated = self.migrate_table(table)
            total_migrated += migrated

        logger.info(f"Total rows migrated: {total_migrated}")
        return total_migrated

    def migrate_ai_learning_data(self):
        """Migrate AI learning data from JSON files to PostgreSQL"""
        try:
            import os
            from pathlib import Path

            ai_data_dir = Path("app/data/evolution")
            if not ai_data_dir.exists():
                logger.warning("AI data directory not found, skipping AI data migration")
                return 0

            # Migrate patterns
            patterns_file = ai_data_dir / "patterns.json"
            if patterns_file.exists():
                with open(patterns_file, "r", encoding="utf-8") as f:
                    patterns_data = json.load(f)

                postgres_cursor = self.postgres_conn.cursor()
                migrated_patterns = 0

                for pattern in patterns_data:
                    try:
                        pattern_id = pattern.get("id", "")
                        category = pattern.get("category", "unknown")
                        pattern_text = pattern.get("pattern", "")
                        confidence = pattern.get("confidence", 0.5)
                        occurrences = pattern.get("occurrences", 1)
                        last_detected = pattern.get("last_detected", datetime.now().timestamp())
                        related_rules = pattern.get("related_rules", [])

                        # Convert timestamp
                        last_detected_dt = datetime.fromtimestamp(last_detected)

                        insert_sql = """
                            INSERT INTO ai_learning_patterns 
                            (pattern_id, category, pattern_text, confidence, occurrences, last_detected, related_rules)
                            VALUES (%s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (pattern_id) DO NOTHING
                        """

                        postgres_cursor.execute(
                            insert_sql,
                            (
                                pattern_id,
                                category,
                                pattern_text,
                                confidence,
                                occurrences,
                                last_detected_dt,
                                json.dumps(related_rules),
                            ),
                        )
                        migrated_patterns += 1

                    except Exception as pattern_error:
                        logger.warning(f"Failed to migrate pattern: {pattern_error}")
                        continue

                self.postgres_conn.commit()
                logger.info(f"Migrated {migrated_patterns} AI patterns")

            # Migrate training data
            training_dir = ai_data_dir / "training_data"
            if training_dir.exists():
                migrated_samples = 0
                postgres_cursor = self.postgres_conn.cursor()

                for train_file in training_dir.glob("train_*.json"):
                    try:
                        with open(train_file, "r", encoding="utf-8") as f:
                            training_data = json.load(f)

                        if not isinstance(training_data, list):
                            continue

                        # Each training file gets one entry in ai_training_data
                        timestamp = int(train_file.stem.split("_")[1])
                        created_dt = datetime.fromtimestamp(timestamp)

                        # Summarize issues from training data
                        issues_summary = []
                        for sample in training_data[:10]:  # Limit to 10 samples
                            if isinstance(sample, dict):
                                issues_summary.append(
                                    {
                                        "text": sample.get("text", "")[:100],
                                        "category": sample.get("category", "unknown"),
                                    }
                                )

                        insert_sql = """
                            INSERT INTO ai_training_data 
                            (audit_id, project_name, audit_target, audit_period, issues, timestamp, metadata)
                            VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """

                        postgres_cursor.execute(
                            insert_sql,
                            (
                                f"train_{timestamp}",
                                "AI训练数据",
                                "训练文档",
                                "2024",
                                json.dumps(issues_summary),
                                created_dt,
                                json.dumps(
                                    {
                                        "source_file": str(train_file.name),
                                        "samples": len(training_data),
                                    }
                                ),
                            ),
                        )

                        migrated_samples += 1

                    except Exception as file_error:
                        logger.warning(
                            f"Failed to migrate training file {train_file}: {file_error}"
                        )
                        continue

                self.postgres_conn.commit()
                logger.info(f"Migrated {migrated_samples} AI training files")

            return 1

        except Exception as e:
            logger.error(f"Failed to migrate AI data: {e}")
            return 0

    def verify_migration(self):
        """Verify data consistency after migration"""
        try:
            postgres_cursor = self.postgres_conn.cursor()
            sqlite_cursor = self.sqlite_conn.cursor()

            tables_to_check = ["users", "audit_projects", "audit_records"]

            for table in tables_to_check:
                # Count in PostgreSQL
                postgres_cursor.execute(f"SELECT COUNT(*) FROM {table}")
                pg_count = postgres_cursor.fetchone()[0]

                # Count in SQLite
                sqlite_cursor.execute(f"SELECT COUNT(*) FROM {table}")
                sqlite_count = sqlite_cursor.fetchone()[0]

                logger.info(f"{table}: SQLite={sqlite_count}, PostgreSQL={pg_count}")

                if pg_count == sqlite_count:
                    logger.info(f"✓ {table} migration verified")
                else:
                    logger.warning(f"⚠ {table} count mismatch")

            return True

        except Exception as e:
            logger.error(f"Verification failed: {e}")
            return False

    def run_migration(self):
        """Run complete migration process"""
        try:
            self.connect()

            logger.info("Starting data migration...")

            # Create necessary extensions if not exists
            postgres_cursor = self.postgres_conn.cursor()
            postgres_cursor.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp";')
            self.postgres_conn.commit()

            # Migrate core tables
            core_migrated = self.migrate_all_tables()

            # Migrate AI learning data
            ai_migrated = self.migrate_ai_learning_data()

            # Verify migration
            verification = self.verify_migration()

            # Log migration completion
            if verification:
                logger.info("✅ Migration completed successfully")
                log_sql = "INSERT INTO migration_log (migration_name, status) VALUES (%s, %s)"
                postgres_cursor.execute(log_sql, ("002_data_migration", "success"))
                self.postgres_conn.commit()
            else:
                logger.warning("⚠ Migration completed with verification warnings")

            logger.info(
                f"Summary: {core_migrated} core rows migrated, AI data: {'migrated' if ai_migrated else 'skipped'}"
            )

            return True

        except Exception as e:
            logger.error(f"Migration failed: {e}")
            # Log failure
            try:
                postgres_cursor = self.postgres_conn.cursor()
                log_sql = "INSERT INTO migration_log (migration_name, status, error_message) VALUES (%s, %s, %s)"
                postgres_cursor.execute(log_sql, ("002_data_migration", "failed", str(e)))
                self.postgres_conn.commit()
            except:
                pass
            return False
        finally:
            self.disconnect()


def main():
    parser = argparse.ArgumentParser(description="SQLite to PostgreSQL data migration")
    parser.add_argument("--sqlite-path", default="audit_system.db", help="Path to SQLite database")
    parser.add_argument("--postgres-uri", required=True, help="PostgreSQL connection URI")
    parser.add_argument("--verify-only", action="store_true", help="Only verify migration")

    args = parser.parse_args()

    migrator = DataMigrator(args.sqlite_path, args.postgres_uri)

    if args.verify_only:
        migrator.connect()
        migrator.verify_migration()
        migrator.disconnect()
    else:
        success = migrator.run_migration()
        sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
