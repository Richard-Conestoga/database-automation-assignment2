import pandas as pd
import pathlib

SRC_FILE = "Taxi_Trips_-_2019.csv"
SAMPLE_FILE = "Taxi_Trips_sample.csv"

# How many rows for your sample
SAMPLE_SIZE = 8000  # between 5000–10000

def create_sample():
    print(f"[📄] Reading from: {SRC_FILE}")
    # Read in chunks to avoid memory pressure
    chunks = pd.read_csv(SRC_FILE, chunksize=100_000)
    sample_df = next(chunks).sample(n=SAMPLE_SIZE, random_state=42)
    sample_df.to_csv(SAMPLE_FILE, index=False)
    print(f"[✅] Sample created: {SAMPLE_FILE} ({len(sample_df):,} rows)")

if __name__ == "__main__":
    create_sample()
