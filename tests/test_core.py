from datetime import date, datetime, timedelta, timezone

from core import TZ, days_word, next_unread, polish_date, reading_order, todays_quote_id

IDS = [f"q{i:03d}" for i in range(50)]


def test_order_is_stable_and_per_user():
    a1 = reading_order(IDS, "Ala@Example.com")
    a2 = reading_order(reversed(IDS), "ala@example.com ")
    b = reading_order(IDS, "bob@example.com")
    assert a1 == a2  # niezależne od kolejności wejścia i wielkości liter e-maila
    assert sorted(a1) == sorted(IDS)
    assert a1 != b


def test_next_unread_skips_read():
    order = ["a", "b", "c"]
    assert next_unread(order, set()) == "a"
    assert next_unread(order, {"a", "c"}) == "b"
    assert next_unread(order, {"a", "b", "c"}) is None


def test_todays_quote_is_latest_read_today_in_warsaw_time():
    today = date(2026, 10, 12)
    # 22:30 UTC 11.10 = 00:30 12.10 w Warszawie → liczy się jako dziś
    reads = [
        ("old", datetime(2026, 10, 11, 8, 0, tzinfo=TZ)),
        ("first", datetime(2026, 10, 11, 22, 30, tzinfo=timezone.utc)),
        ("second", datetime(2026, 10, 12, 9, 0, tzinfo=TZ)),
    ]
    known = {"old", "first", "second"}
    assert todays_quote_id(reads, today, known) == "second"
    assert todays_quote_id(reads, today + timedelta(days=1), known) is None


def test_todays_quote_ignores_ids_missing_from_collection():
    today = date(2026, 10, 12)
    reads = [("gone", datetime(2026, 10, 12, 9, 0, tzinfo=TZ))]
    assert todays_quote_id(reads, today, {"other"}) is None


def test_polish_date():
    assert polish_date(date(2026, 10, 12)) == "poniedziałek, 12 października"


def test_normalize_email():
    from core import normalize_email

    assert normalize_email("  Ala@Gmail.COM ") == "ala@gmail.com"
    assert normalize_email("ala") is None
    assert normalize_email("ala@gmail") is None
    assert normalize_email("a la@gmail.com") is None


def test_days_word():
    assert [days_word(n) for n in (0, 1, 2, 5, 21)] == ["dni", "dzień", "dni", "dni", "dni"]
