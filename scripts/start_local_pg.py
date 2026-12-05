"""Initialize (if needed) and start a local PostgreSQL 19 instance on Windows.

Works around the Windows 11 `Turkish_Türkiye.1254` EDB installer `initdb` bug by
initializing a clean UTF-8 cluster (`--locale=C`) under `%LOCALAPPDATA%\\PostgreSQL19\\data`
with `scram-sha-256` authentication using `DB_PASSWORD` from `.env`.
"""

import os
from pathlib import Path
import subprocess
import sys
import tempfile

from dotenv import load_dotenv

load_dotenv()

PG_BIN = Path(r"C:\Program Files\PostgreSQL\19\bin")
DATA_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PostgreSQL19" / "data"
LOG_FILE = DATA_DIR.parent / "postgresql19.log"


def main() -> int:
    pg_isready = PG_BIN / "pg_isready.exe"
    initdb = PG_BIN / "initdb.exe"
    pg_ctl = PG_BIN / "pg_ctl.exe"

    if not initdb.exists():
        print(f"PostgreSQL 19 binaries not found at {PG_BIN}", file=sys.stderr)
        return 1

    port = os.getenv("DB_PORT", "5432")
    ready = subprocess.run(
        [str(pg_isready), "-h", "127.0.0.1", "-p", port],
        capture_output=True,
        text=True,
    )
    if ready.returncode == 0:
        print(f"PostgreSQL 19 is already running on 127.0.0.1:{port}.")
        return 0

    DATA_DIR.parent.mkdir(parents=True, exist_ok=True)

    if not (DATA_DIR / "PG_VERSION").exists():
        db_user = os.getenv("DB_USER", "postgres")
        db_pw = os.getenv("DB_PASSWORD", "")
        if not db_pw or db_pw == "YOUR_POSTGRES_PASSWORD_HERE":
            print("Set a real DB_PASSWORD in .env before initializing PostgreSQL.", file=sys.stderr)
            return 1

        print(f"Initializing UTF-8 PostgreSQL 19 cluster at {DATA_DIR}...")
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as tf:
            tf.write(db_pw + "\n")
            pw_path = Path(tf.name)

        try:
            subprocess.run(
                [
                    str(initdb),
                    "-D",
                    str(DATA_DIR),
                    "-U",
                    db_user,
                    "-E",
                    "UTF8",
                    "--locale=C",
                    "-A",
                    "scram-sha-256",
                    f"--pwfile={pw_path}",
                ],
                check=True,
            )
        finally:
            pw_path.unlink(missing_ok=True)

    print(f"Starting PostgreSQL 19 on port {port}...")
    subprocess.run(
        [
            str(pg_ctl),
            "-D",
            str(DATA_DIR),
            "-l",
            str(LOG_FILE),
            "-o",
            f"-p {port}",
            "-w",
            "start",
        ],
        check=True,
    )
    print(f"PostgreSQL 19 is running (logs: {LOG_FILE}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
