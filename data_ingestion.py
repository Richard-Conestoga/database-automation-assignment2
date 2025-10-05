import os
import time
import psutil
import pymysql
import pandas as pd
import numpy as np
from dotenv import load_dotenv
from datetime import datetime

# Load environment variables
load_dotenv()

# MySQL configuration
HOST = os.getenv("MYSQL_HOST", "localhost")
PORT = int(os.getenv("MYSQL_PORT", 3306))
USER = os.getenv("MYSQL_USER", "root")
PWD = os.getenv("MYSQL_PASSWORD", "")
DB = os.getenv("MYSQL_DB", "chicago_taxi")

# File to ingest
CSV_FILENAME = "Taxi_Trips_sample.csv"
BATCH_SIZE = 5000


def create_table_if_not_exists(conn):
    """Create taxi_trips table with inferred schema if not exists."""
    with conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS taxi_trips (
                trip_start_timestamp DATETIME,
                trip_end_timestamp DATETIME,
                trip_miles FLOAT,
                fare FLOAT,
                trip_total FLOAT,
                payment_type VARCHAR(50),
                company VARCHAR(100),
                pickup_centroid_latitude FLOAT,
                pickup_centroid_longitude FLOAT,
                dropoff_centroid_latitude FLOAT,
                dropoff_centroid_longitude FLOAT,
                ingest_time DATETIME
            );
        """)
    conn.commit()


def clean_chunk(df: pd.DataFrame) -> pd.DataFrame:
    """Clean and standardize a single chunk of data."""
    df = df.copy()

    # Normalize column names
    df.columns = [c.strip().replace(" ", "_").lower() for c in df.columns]

    # Rename for convenience
    colmap = {
        "trip_start_timestamp": "trip_start_timestamp",
        "trip_end_timestamp": "trip_end_timestamp",
        "trip_miles": "trip_miles",
        "fare": "fare",
        "trip_total": "trip_total",
        "payment_type": "payment_type",
        "company": "company",
        "pickup_centroid_latitude": "pickup_centroid_latitude",
        "pickup_centroid_longitude": "pickup_centroid_longitude",
        "dropoff_centroid_latitude": "dropoff_centroid_latitude",
        "dropoff_centroid_longitude": "dropoff_centroid_longitude",
    }
    df = df.rename(columns=colmap)

    # Convert date strings to datetime
    datetime_format = "%m/%d/%Y %I:%M:%S %p"
    for col in ["trip_start_timestamp", "trip_end_timestamp"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], format=datetime_format, errors="coerce")

    # Convert monetary columns from "$1,234.56" to float
    money_cols = ["fare", "trip_total"]
    for col in money_cols:
        if col in df.columns:
            df[col] = df[col].astype(str).str.replace(r"[\$,]", "", regex=True)
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Clean trip_miles (remove commas, convert to float)
    if "trip_miles" in df.columns:
        df["trip_miles"] = df["trip_miles"].astype(str).str.replace(",", "")
        df["trip_miles"] = pd.to_numeric(df["trip_miles"], errors="coerce")

    # Convert lat/longs to float
    latlong_cols = [
        "pickup_centroid_latitude",
        "pickup_centroid_longitude",
        "dropoff_centroid_latitude",
        "dropoff_centroid_longitude"
    ]
    for col in latlong_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Drop rows with missing required values
    required = ["trip_start_timestamp", "trip_end_timestamp", "fare", "trip_total"]
    df = df.replace([np.inf, -np.inf], np.nan)
    df = df.dropna(subset=required)

    # Remove rows with negative values
    for col in ["fare", "trip_total", "trip_miles"]:
        if col in df.columns:
            df = df[df[col].fillna(0) >= 0]

    # Add ingestion timestamp
    df["ingest_time"] = datetime.now()

    # Select only columns that exist in the destination table
    expected_columns = [
        "trip_start_timestamp", "trip_end_timestamp", "trip_miles",
        "fare", "trip_total", "payment_type", "company",
        "pickup_centroid_latitude", "pickup_centroid_longitude",
        "dropoff_centroid_latitude", "dropoff_centroid_longitude",
        "ingest_time"
    ]
    df = df[[col for col in expected_columns if col in df.columns]]

    return df


def insert_batch(conn, df: pd.DataFrame):
    """Insert a batch of cleaned records into MySQL."""
    if df.empty:
        return

    # Optional idempotency: delete existing records with same trip_start and end
    with conn.cursor() as cur:
        timestamps = df[["trip_start_timestamp", "trip_end_timestamp"]].drop_duplicates()
        for _, row in timestamps.iterrows():
            cur.execute("""
                DELETE FROM taxi_trips
                WHERE trip_start_timestamp = %s AND trip_end_timestamp = %s
            """, (row["trip_start_timestamp"], row["trip_end_timestamp"]))
        conn.commit()

    # Final safety: replace NaN and NaT with None
    df = df.replace({np.nan: None, pd.NaT: None})

    # Convert to list of tuples safely
    data = [tuple(None if pd.isna(val) else val for val in row) for row in df.to_numpy()]

    placeholders = ",".join(["%s"] * len(df.columns))
    sql = f"""
        INSERT INTO taxi_trips ({",".join(df.columns)})
        VALUES ({placeholders})
    """

    with conn.cursor() as cur:
        cur.executemany(sql, data)
    conn.commit()


def ingest_csv():
    """Main ingestion workflow."""
    print(f"[🚀] Starting ingestion: {CSV_FILENAME}")
    start_time = time.time()

    conn = pymysql.connect(
        host=HOST,
        port=PORT,
        user=USER,
        password=PWD,
        database=DB,
        charset="utf8mb4",
        autocommit=False
    )

    create_table_if_not_exists(conn)

    total_rows = 0
    for chunk in pd.read_csv(CSV_FILENAME, chunksize=BATCH_SIZE):
        df = clean_chunk(chunk)
        if df.empty:
            continue
        insert_batch(conn, df)
        total_rows += len(df)

    elapsed = time.time() - start_time
    mem = psutil.Process().memory_info().rss / 1024**2

    print(f"[✅] {total_rows:,} rows ingested in {elapsed:.2f}s "
          f"({total_rows / elapsed:.2f} rows/s), RAM: {mem:.1f} MB")

    # Verify row count and total fare
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*), SUM(fare) FROM taxi_trips;")
        count, total_fare = cur.fetchone()
        print(f"[📊] Total rows in DB: {count:,}")
        print(f"[💰] Total fare: ${total_fare:,.2f}" if total_fare else "[💰] Total fare: $0.00")

    conn.close()


if __name__ == "__main__":
    ingest_csv()
