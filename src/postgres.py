import os
from pathlib import Path

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

psycopg2.extras.register_uuid()  # lets us pass and receive uuid.UUID values


def connect() -> psycopg2.extensions.connection:
    """Open a connection using the settings in .env. The caller closes it."""
    load_dotenv(ENV_FILE)

    missing = [key for key in ("db_host", "db_user", "db_pass") if not os.environ.get(key)]
    if missing:
        raise RuntimeError(f"Missing database settings: {', '.join(missing)}. Set them in {ENV_FILE}")

    return psycopg2.connect(
        host=os.environ["db_host"],
        user=os.environ["db_user"],
        password=os.environ["db_pass"],
        port=os.environ.get("db_port") or None,    # optional, defaults to 5432
        dbname=os.environ.get("db_name") or None,  # optional, defaults to the user name
    )
