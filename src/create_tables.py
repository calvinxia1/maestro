"""Create any missing tables: python src/create_tables.py"""

from contextlib import closing
from pathlib import Path

from postgres import connect

SCHEMA = Path(__file__).with_name("schema.sql")


def create_tables(conn) -> None:
    with conn, conn.cursor() as cur:
        cur.execute(SCHEMA.read_text(encoding="utf-8"))


if __name__ == "__main__":
    with closing(connect()) as conn:
        create_tables(conn)
    print("Tables are ready")
