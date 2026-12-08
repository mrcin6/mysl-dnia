"""Logika wyboru myśli dnia — bez zależności od Streamlit i bazy danych."""

import random
import re
from collections.abc import Iterable
from datetime import date, datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Warsaw")

WEEKDAYS = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]
MONTHS = [
    "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca",
    "lipca", "sierpnia", "września", "października", "listopada", "grudnia",
]

Read = tuple[str, datetime]  # (quote_id, read_at — świadomy strefy czasowej)


def reading_order(quote_ids: Iterable[str], email: str) -> list[str]:
    """Stała, losowa kolejność cytatów — inna dla każdego użytkownika, nigdzie nie zapisywana."""
    order = sorted(quote_ids)
    random.Random(email.strip().lower()).shuffle(order)
    return order


def next_unread(order: list[str], read_ids: set[str]) -> str | None:
    return next((qid for qid in order if qid not in read_ids), None)


def todays_quote_id(reads: list[Read], today: date, known_ids: set[str]) -> str | None:
    """Ostatnia myśl odsłonięta dziś (czas polski) — tam, gdzie użytkownik skończył czytać."""
    todays = [r for r in reads if r[0] in known_ids and r[1].astimezone(TZ).date() == today]
    return max(todays, key=lambda r: r[1])[0] if todays else None


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(raw: str) -> str | None:
    """Zwraca e-mail małymi literami albo None, jeśli nie wygląda na adres e-mail."""
    email = raw.strip().lower()
    return email if EMAIL_RE.match(email) else None


def days_word(n: int) -> str:
    """Odmiana: 1 dzień, 2 dni, 5 dni."""
    return "dzień" if n == 1 else "dni"


def polish_date(d: date) -> str:
    return f"{WEEKDAYS[d.weekday()]}, {d.day} {MONTHS[d.month - 1]}"
