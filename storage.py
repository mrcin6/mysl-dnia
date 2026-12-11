"""Baza aplikacji: cytaty (`quotes`), postęp czytania (`reads`), lista dostępu (`allowed_users`),
schowek ulubionych myśli (`saved`).

Działa na tym samym SQL w SQLite (lokalnie) i Postgresie (Supabase, produkcja).
"""

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from core import Read

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS reads (
        user_email TEXT NOT NULL,
        quote_id   TEXT NOT NULL,
        read_at    TIMESTAMP WITH TIME ZONE NOT NULL,
        PRIMARY KEY (user_email, quote_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS allowed_users (
        email    TEXT PRIMARY KEY,
        added_at TIMESTAMP WITH TIME ZONE NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS quotes (
        id      TEXT PRIMARY KEY,
        author  TEXT NOT NULL,
        work    TEXT NOT NULL,
        source  TEXT NOT NULL,
        text    TEXT NOT NULL,
        context TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS saved (
        user_email TEXT NOT NULL,
        quote_id   TEXT NOT NULL,
        saved_at   TIMESTAMP WITH TIME ZONE NOT NULL,
        PRIMARY KEY (user_email, quote_id)
    )
    """,
]
TABLES = ["reads", "allowed_users", "quotes", "saved"]
QUOTE_FIELDS = ["id", "author", "work", "source", "text", "context"]


def ensure_schema(session: Session) -> None:
    for statement in SCHEMA:
        session.execute(text(statement))
    if session.get_bind().dialect.name == "postgresql":
        # Supabase udostępnia tabele schematu public przez swoje REST API; RLS bez reguł
        # blokuje ten dostęp. Aplikacja łączy się bezpośrednio jako właściciel tabel,
        # więc RLS jej nie dotyczy.
        for table in TABLES:
            session.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
    session.commit()


def load_quotes(session: Session) -> dict[str, dict]:
    rows = session.execute(text(f"SELECT {', '.join(QUOTE_FIELDS)} FROM quotes ORDER BY id")).mappings().all()
    return {row["id"]: dict(row) for row in rows}


def upsert_quotes(session: Session, quotes: list[dict]) -> None:
    columns = ", ".join(QUOTE_FIELDS)
    params = ", ".join(f":{f}" for f in QUOTE_FIELDS)
    updates = ", ".join(f"{f} = excluded.{f}" for f in QUOTE_FIELDS if f != "id")
    session.execute(
        text(f"INSERT INTO quotes ({columns}) VALUES ({params}) ON CONFLICT (id) DO UPDATE SET {updates}"),
        [{f: q.get(f) for f in QUOTE_FIELDS} for q in quotes],
    )
    session.commit()


def list_allowed(session: Session) -> list[tuple[str, int]]:
    """Osoby z dostępem i liczba przeczytanych przez nie myśli."""
    rows = session.execute(
        text(
            "SELECT a.email, COUNT(r.quote_id) FROM allowed_users a "
            "LEFT JOIN reads r ON r.user_email = a.email "
            "GROUP BY a.email ORDER BY a.email"
        )
    ).all()
    return [(email, count) for email, count in rows]


def is_allowed(session: Session, email: str) -> bool:
    row = session.execute(text("SELECT 1 FROM allowed_users WHERE email = :email"), {"email": email}).first()
    return row is not None


def add_allowed(session: Session, email: str, when: datetime) -> None:
    session.execute(
        text("INSERT INTO allowed_users (email, added_at) VALUES (:email, :at) ON CONFLICT (email) DO NOTHING"),
        {"email": email, "at": when.isoformat()},
    )
    session.commit()


def remove_allowed(session: Session, email: str) -> None:
    """Odbiera dostęp; postęp czytania (tabela reads) zostaje."""
    session.execute(text("DELETE FROM allowed_users WHERE email = :email"), {"email": email})
    session.commit()


def count_reads(session: Session, email: str) -> int:
    return session.execute(
        text("SELECT COUNT(*) FROM reads WHERE user_email = :email"), {"email": email}
    ).scalar_one()


def load_reads(session: Session, email: str) -> list[Read]:
    rows = session.execute(
        text("SELECT quote_id, read_at FROM reads WHERE user_email = :email"),
        {"email": email},
    ).all()
    # Postgres zwraca datetime, SQLite — tekst ISO.
    return [(qid, at if isinstance(at, datetime) else datetime.fromisoformat(at)) for qid, at in rows]


def mark_read(session: Session, email: str, quote_id: str, when: datetime) -> None:
    session.execute(
        text(
            "INSERT INTO reads (user_email, quote_id, read_at) VALUES (:email, :qid, :at) "
            "ON CONFLICT (user_email, quote_id) DO NOTHING"
        ),
        {"email": email, "qid": quote_id, "at": when.isoformat()},
    )
    session.commit()


def load_saved(session: Session, email: str) -> list[str]:
    """Identyfikatory myśli w schowku, od ostatnio zapisanej."""
    rows = session.execute(
        text("SELECT quote_id FROM saved WHERE user_email = :email ORDER BY saved_at DESC, quote_id"),
        {"email": email},
    ).all()
    return [qid for (qid,) in rows]


def save_quote(session: Session, email: str, quote_id: str, when: datetime) -> None:
    session.execute(
        text(
            "INSERT INTO saved (user_email, quote_id, saved_at) VALUES (:email, :qid, :at) "
            "ON CONFLICT (user_email, quote_id) DO NOTHING"
        ),
        {"email": email, "qid": quote_id, "at": when.isoformat()},
    )
    session.commit()


def unsave_quote(session: Session, email: str, quote_id: str) -> None:
    session.execute(
        text("DELETE FROM saved WHERE user_email = :email AND quote_id = :qid"),
        {"email": email, "qid": quote_id},
    )
    session.commit()
