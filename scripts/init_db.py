"""Create the schema (and optionally load seed data) using the files in db/.

    python scripts/init_db.py            # schema only
    python scripts/init_db.py --seed     # schema + sample data
    python scripts/init_db.py --reset    # DROP everything first (destructive!)
"""
import argparse
import os
import sys
from pathlib import Path

import psycopg

DB_DIR = Path(__file__).resolve().parent.parent / "db"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", action="store_true", help="also load db/seed.sql")
    parser.add_argument("--reset", action="store_true", help="drop all tables first")
    args = parser.parse_args()

    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("DATABASE_URL is not set.")
    with psycopg.connect(url, autocommit=True) as conn:
        if args.reset:
            conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
            print("Dropped and recreated schema 'public'.")
        conn.execute((DB_DIR / "schema.sql").read_text())
        print("Schema created.")
        if args.seed:
            conn.execute((DB_DIR / "seed.sql").read_text())
            print("Seed data loaded.")


if __name__ == "__main__":
    main()
