# Chicago Taxi Data Automation

This project automates the ingestion, backup, and deployment of schema changes for a MySQL database using Chicago taxi data.

##  Project Structure

```

.
├── Taxi_Trips_sample.csv         # Input data
├── .env                          # Environment configuration (not committed)
├── data_ingestion.py            # Reads, cleans, and ingests data into MySQL
├── backup_script.py             # Creates timestamped backups
├── deploy_changes.py            # Applies safe, idempotent schema changes
├── create_sample.py             # Creates a sample of the original csv file (for small size file)
├── backups/                     # Backup files (auto-created)
├── deploy_changes.log           # Schema deployment logs
└── backup.log                   # Backup process logs

````

---

##  Requirements

- Python 3.12.3
- MySQL Server 8.0.43
- `.env` file configured

---

##  Usage

### 1. Ingest Taxi Data

Reads CSV in chunks, cleans, and inserts into the MySQL database.

```bash
python3 data_ingestion.py
```

#### Features:

* Cleans bad/missing data
* Parses dates, filters invalid fares/miles
* Tracks ingestion speed, memory
* Verifies DB row counts + total fare
* Idempotent (safe to re-run)

---

### 2. Create Database Backups

Creates timestamped `.sql.gz` backups, and keeps only the latest 3.

```bash
python3 backup_script.py
```

#### Features:

* Uses `mysqldump + gzip`
* Saves to `./backups` or `$BACKUP_DIR`
* Rotates old backups
* Logs size, status, and errors

---

### 3. Apply Schema Changes

Applies schema migrations safely using transactions. Skips already-applied changes.

```bash
python3 deploy_changes.py
```

#### Features:

* Checks `schema_migrations` table
* Runs safe `CREATE INDEX`, `CREATE TABLE`, etc.
* Uses transactions
* Logs success/failure per version

---

