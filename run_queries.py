"""Run named SQL queries against data/care.db and save results in outputs/."""

from pathlib import Path
import re
import sqlite3
import pandas as pd

BASE = Path(__file__).resolve().parent
OUTPUTS = BASE / "outputs"
DB_PATH = BASE / "data" / "care.db"
SQL_PATH = BASE / "queries.sql"

OUTPUTS.mkdir(parents=True, exist_ok=True)

con = sqlite3.connect(DB_PATH)
con.execute("PRAGMA foreign_keys = ON")

try:
    text = SQL_PATH.read_text(encoding="utf-8")
    parts = re.split(r"^-- name: (\\w+)\\s*$", text, flags=re.M)

    for name, sql in zip(parts[1::2], parts[2::2]):
        df = pd.read_sql_query(sql.strip().rstrip(";"), con)
        df.to_csv(OUTPUTS / f"sql_{name}.csv", index=False)
        print(name, df.shape)
finally:
    con.close()
