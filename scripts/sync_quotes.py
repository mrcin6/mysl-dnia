"""Wgrywa data/quotes.json do tabeli `quotes` w bazie aplikacji.

Bazę wskazuje [connections.sql].url w .streamlit/secrets.toml (Supabase);
bez tego wpisu — lokalny plik data/local.db. Istniejące cytaty są aktualizowane
(np. o nowe interpretacje), postęp użytkowników zostaje nietknięty.

  .venv/bin/python scripts/sync_quotes.py
"""

import json
import sys
import tomllib
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import storage  # noqa: E402

QUOTES = ROOT / "data" / "quotes.json"
SECRETS = ROOT / ".streamlit" / "secrets.toml"
LOCAL_DB_URL = f"sqlite:///{ROOT / 'data' / 'local.db'}"


def database_url() -> str:
    if SECRETS.exists():
        secrets = tomllib.loads(SECRETS.read_text(encoding="utf-8"))
        url = secrets.get("connections", {}).get("sql", {}).get("url")
        if url:
            return url
    return LOCAL_DB_URL


def main():
    quotes = json.loads(QUOTES.read_text(encoding="utf-8"))
    url = database_url()
    engine = create_engine(url)
    with Session(engine) as session:
        storage.ensure_schema(session)
        storage.upsert_quotes(session, quotes)
        in_db = storage.load_quotes(session)
    with_context = sum(1 for q in in_db.values() if q["context"])
    target = "Supabase/Postgres" if url.startswith("postgresql") else "lokalna baza SQLite"
    print(f"Wgrano {len(quotes)} myśli → {target}. W bazie: {len(in_db)}, z interpretacją: {with_context}.")


if __name__ == "__main__":
    main()
