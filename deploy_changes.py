import os
import pymysql
import logging
from dotenv import load_dotenv
from datetime import datetime

# Load environment variables
load_dotenv()

# DB config
HOST = os.getenv("MYSQL_HOST", "localhost")
PORT = int(os.getenv("MYSQL_PORT", 3306))
USER = os.getenv("MYSQL_USER", "root")
PWD = os.getenv("MYSQL_PASSWORD", "")
DB = os.getenv("MYSQL_DB", "chicago_taxi")

# Log config
LOG_FILE = "deploy_changes.log"
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

# Schema changes: version -> SQL
SCHEMA_CHANGES = {
    "001_add_trip_miles_index": {
        "type": "index",
        "name": "idx_trip_miles",
        "table": "taxi_trips",
        "sql": "CREATE INDEX idx_trip_miles ON taxi_trips(trip_miles)"
    },
    "002_create_summary_table": {
        "type": "sql",
        "sql": """
            CREATE TABLE IF NOT EXISTS taxi_trip_summary (
                trip_date DATE PRIMARY KEY,
                total_trips INT NOT NULL,
                total_fare DECIMAL(10,2) NOT NULL
            );
        """
    },
}


def get_connection():
    return pymysql.connect(
        host=HOST,
        port=PORT,
        user=USER,
        password=PWD,
        database=DB,
        charset="utf8mb4",
        autocommit=False,
        cursorclass=pymysql.cursors.DictCursor,
    )


def ensure_migrations_table(conn):
    with conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version VARCHAR(50) PRIMARY KEY,
                applied_at DATETIME NOT NULL
            );
        """)
    conn.commit()


def has_been_applied(conn, version):
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM schema_migrations WHERE version = %s", (version,))
        return cur.fetchone() is not None


def record_migration(conn, version):
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (%s, %s)",
            (version, datetime.now())
        )
    conn.commit()


def index_exists(conn, table_name, index_name):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT COUNT(*) as count
            FROM information_schema.statistics
            WHERE table_schema = %s AND table_name = %s AND index_name = %s
        """, (DB, table_name, index_name))
        return cur.fetchone()["count"] > 0


def apply_change(conn, version, change):
    logging.info(f"Applying schema change '{version}'")

    try:
        with conn.cursor() as cur:
            if change["type"] == "sql":
                cur.execute(change["sql"])

            elif change["type"] == "index":
                if index_exists(conn, change["table"], change["name"]):
                    logging.info(f"Index '{change['name']}' already exists on '{change['table']}', skipping.")
                    return
                cur.execute(change["sql"])

        record_migration(conn, version)
        conn.commit()
        logging.info(f"Successfully applied '{version}'")

    except Exception as e:
        conn.rollback()
        logging.error(f"Failed to apply '{version}': {e}")
        raise


def main():
    conn = get_connection()
    try:
        ensure_migrations_table(conn)
        for version, change in SCHEMA_CHANGES.items():
            if has_been_applied(conn, version):
                logging.info(f"Schema change '{version}' already applied, skipping.")
                continue
            apply_change(conn, version, change)
        print("[✅] Schema changes deployment complete.")
    except Exception as e:
        print(f"[❌] Deployment failed: {e}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
