import os
import pathlib
import subprocess
import datetime
import logging

from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# DB config
HOST = os.getenv("MYSQL_HOST", "localhost")
PORT = int(os.getenv("MYSQL_PORT", 3306))
USER = os.getenv("MYSQL_USER", "root")
PWD = os.getenv("MYSQL_PASSWORD", "")
DB = os.getenv("MYSQL_DB", "taxi_db")

# Backup directory
BACKUP_DIR = pathlib.Path(os.getenv("BACKUP_DIR", "./backups"))
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

# Log file
LOG_FILE = BACKUP_DIR / "backup.log"
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)


def create_backup():
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = BACKUP_DIR / f"{DB}_backup_{timestamp}.sql.gz"

    logging.info(f"Starting backup for database '{DB}'")

    start_time = datetime.datetime.now()

    # Set MYSQL_PWD environment variable to avoid password in command line args
    env = os.environ.copy()
    env["MYSQL_PWD"] = PWD

    try:
        # Run mysqldump and gzip
        cmd = [
            "mysqldump",
            f"-h{HOST}",
            f"-P{PORT}",
            f"-u{USER}",
            DB,
        ]
        with open(backup_file, "wb") as f_out:
            proc_dump = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
            proc_gzip = subprocess.Popen(["gzip"], stdin=proc_dump.stdout, stdout=f_out)
            proc_dump.stdout.close()

            _, dump_err = proc_dump.communicate()
            gzip_out, gzip_err = proc_gzip.communicate()

            if proc_dump.returncode != 0:
                logging.error(f"mysqldump failed: {dump_err.decode().strip()}")
                backup_file.unlink(missing_ok=True)
                return None
            if proc_gzip.returncode != 0:
                logging.error(f"gzip failed: {gzip_err.decode().strip()}")
                backup_file.unlink(missing_ok=True)
                return None

        elapsed = (datetime.datetime.now() - start_time).total_seconds()
        size_mb = backup_file.stat().st_size / 1024**2
        logging.info(f"Backup successful: {backup_file.name} ({size_mb:.2f} MB) in {elapsed:.2f}s")

    except Exception as e:
        logging.error(f"Backup failed with exception: {e}")
        if backup_file.exists():
            backup_file.unlink()
        return None

    return backup_file


def rotate_backups(keep=3):
    backups = sorted(BACKUP_DIR.glob(f"{DB}_backup_*.sql.gz"), key=os.path.getmtime, reverse=True)
    for old_file in backups[keep:]:
        try:
            logging.info(f"Removing old backup: {old_file.name}")
            old_file.unlink()
        except Exception as e:
            logging.error(f"Failed to remove {old_file.name}: {e}")


if __name__ == "__main__":
    backup_file = create_backup()
    if backup_file:
        rotate_backups(keep=3)
        print(f"[✅] Backup complete: {backup_file.name}")
    else:
        print("[❌] Backup failed — see logs for details.")
