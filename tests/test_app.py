"""Test całej aplikacji w trybie testowym Streamlit, na tymczasowej bazie SQLite."""

from pathlib import Path

import pytest
import streamlit as st
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from streamlit.testing.v1 import AppTest

import storage

ROOT = Path(__file__).resolve().parent.parent
# Wymyślone cytaty — testy nie potrzebują prawdziwych tekstów (nie ma ich w publicznym repo).
QUOTES = [
    {"id": f"t-{i:02d}", "author": "Autor", "work": "Dzieło", "source": f"Rozdział {i}",
     "text": f"Myśl testowa numer {i}.", "context": f"Komentarz {i}." if i % 2 else None}
    for i in range(1, 8)
]


def seed(db_url: str) -> None:
    with Session(create_engine(db_url)) as session:
        storage.ensure_schema(session)
        storage.upsert_quotes(session, QUOTES)


@pytest.fixture
def make_app(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    db_url = f"sqlite:///{tmp_path / 'test.db'}"
    seed(db_url)

    def factory(email="ala@example.com"):
        st.cache_resource.clear()
        st.cache_data.clear()
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
        at.secrets["dev_user_email"] = email
        at.secrets["connections"] = {"sql": {"url": db_url}}
        return at

    return factory


def shown_quote_text(at) -> str:
    in_stash = {id(m.proto) for e in at.expander for m in e.markdown}
    html_blocks = [m.value for m in at.markdown if 'class="quote"' in m.value and id(m.proto) not in in_stash]
    assert len(html_blocks) == 1
    return html_blocks[0]


def test_same_quote_on_reload_and_next_advances(make_app):
    at = make_app().run()
    assert not at.exception
    first = shown_quote_text(at)
    assert "Przeczytane: 1 z" in at.get("progress")[0].proto.text

    at = make_app().run()  # ponowne otwarcie tego samego dnia
    assert shown_quote_text(at) == first

    at.button[0].click().run()  # „Następna myśl →”
    second = shown_quote_text(at)
    assert second != first
    assert "Przeczytane: 2 z" in at.get("progress")[0].proto.text

    at = make_app().run()  # po odświeżeniu zostajemy przy ostatnio odsłoniętej
    assert shown_quote_text(at) == second


def test_users_have_separate_progress(make_app):
    make_app("ala@example.com").run().button[0].click().run()
    at = make_app("bob@example.com").run()
    assert "Przeczytane: 1 z" in at.get("progress")[0].proto.text


def test_missing_login_config_shows_error(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    st.cache_resource.clear()
    st.cache_data.clear()
    at = AppTest.from_file(str(ROOT / "app.py"))
    at.secrets["connections"] = {"sql": {"url": f"sqlite:///{tmp_path / 'x.db'}"}}
    at.run()
    assert at.error and "Brak konfiguracji logowania" in at.error[0].value


def test_admin_panel_hidden_for_regular_user(make_app):
    at = make_app().run()
    assert not any("Panel administratora" in e.label for e in at.expander)


def test_admin_adds_and_removes_user(make_app):
    at = make_app("szef@example.com")
    at.secrets["admin_emails"] = ["szef@example.com"]
    at.run()
    assert "Panel administratora" in at.expander[0].label

    at.text_input(key="new_email").input("nie-email").run()
    add = next(b for b in at.button if b.label == "Dodaj osobę")
    add.click().run()
    assert any("nie wygląda na adres" in e.value for e in at.error)

    at.text_input(key="new_email").input(" Zona@Gmail.com ").run()
    next(b for b in at.button if b.label == "Dodaj osobę").click().run()
    assert any("zona@gmail.com · przeczytane: 0" in m.value for m in at.markdown)
    assert at.text_input(key="new_email").value == ""

    at.button(key="remove-zona@gmail.com").click().run()
    assert not any("zona@gmail.com" in m.value for m in at.markdown)
    assert any("Nikt poza administratorem" in c.value for c in at.caption)


def test_empty_database_shows_hint(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    st.cache_resource.clear()
    st.cache_data.clear()
    at = AppTest.from_file(str(ROOT / "app.py"))
    at.secrets["dev_user_email"] = "ala@example.com"
    at.secrets["connections"] = {"sql": {"url": f"sqlite:///{tmp_path / 'empty.db'}"}}
    at.run()
    assert at.warning and "sync_quotes" in at.warning[0].value


def test_unreachable_database_shows_polish_hint(monkeypatch):
    monkeypatch.chdir(ROOT)
    st.cache_resource.clear()
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    at.secrets["dev_user_email"] = "ala@example.com"
    # Port, na którym nic nie nasłuchuje — połączenie od razu odmówione.
    at.secrets["connections"] = {"sql": {"url": "postgresql+psycopg2://u:p@127.0.0.1:1/db"}}
    at.run()
    assert not at.exception
    assert "Nie udało się połączyć z bazą danych" in at.error[0].value
    assert ":p@" not in at.error[0].value


def test_save_quote_to_stash_and_remove(make_app):
    at = make_app().run()
    assert not at.expander  # pusty schowek jest ukryty
    first = shown_quote_text(at)
    assert at.button(key="toggle-save").label.startswith("☆")

    at.button(key="toggle-save").click().run()
    assert at.button(key="toggle-save").label.startswith("★")
    assert at.expander[0].label == "Twój schowek · 1"

    at.button[0].click().run()  # „Następna myśl →” — schowek zostaje
    assert shown_quote_text(at) != first
    assert at.button(key="toggle-save").label.startswith("☆")
    stash = [m.value for m in at.expander[0].markdown if 'class="quote"' in m.value]
    assert stash == [first]

    saved_id = next(q["id"] for q in QUOTES if q["text"] in first)
    at.button(key=f"unsave-{saved_id}").click().run()
    assert not at.expander


def test_stash_is_per_user(make_app):
    make_app("ala@example.com").run().button(key="toggle-save").click().run()
    at = make_app("bob@example.com").run()
    assert not at.expander
