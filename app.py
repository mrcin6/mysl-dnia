"""Myśl dnia — Seneka i Marek Aureliusz. Interfejs Streamlit (mobile first)."""

import html
import logging
from datetime import datetime

import streamlit as st
from sqlalchemy.exc import OperationalError

import storage
from core import TZ, days_word, next_unread, normalize_email, polish_date, reading_order, todays_quote_id

LOCAL_DB_URL = "sqlite:///data/local.db"

st.set_page_config(page_title="Myśl dnia", page_icon="🏛️", layout="centered")

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Lora:ital,wght@0,400;0,600;1,400&display=swap');
    .block-container { max-width: 40rem; padding: 1.5rem 1rem 3rem; }
    [data-testid="stSidebarCollapsedControl"], footer { display: none; }
    .date { color: #8a7b6a; font-size: 0.9rem; letter-spacing: 0.02em; margin-bottom: 1.25rem; }
    .quote {
        font-family: 'Lora', Georgia, serif; font-size: 1.2rem; line-height: 1.65;
        border-left: 3px solid #8a5a2b; padding: 0.25rem 0 0.25rem 1rem; margin: 0;
    }
    .attribution { color: #6b5d4f; font-size: 0.95rem; margin: 0.9rem 0 1.75rem 1.1rem; }
    .attribution b { color: #2b2620; font-weight: 600; }
    .context-label {
        font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.08em;
        color: #8a5a2b; font-weight: 600; margin-bottom: 0.35rem;
    }
    .context { font-size: 1rem; line-height: 1.6; margin-bottom: 1.75rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


def secret(key: str, default=None):
    try:
        return st.secrets.get(key, default)
    except Exception:  # brak pliku secrets.toml
        return default


def admin_emails() -> set[str]:
    return {e.strip().lower() for e in secret("admin_emails", [])}


def current_user_email(conn) -> str:
    """Zwraca e-mail zalogowanego użytkownika albo zatrzymuje skrypt (ekran logowania / brak dostępu)."""
    auth_enabled = secret("auth") is not None
    if auth_enabled:
        if not st.user.is_logged_in:
            st.title("Myśl dnia")
            st.write("Codziennie jedna myśl Seneki albo Marka Aureliusza — z krótkim komentarzem na dziś.")
            st.button("Zaloguj się kontem Google", type="primary", width="stretch", on_click=st.login)
            st.stop()
        email = st.user.email.strip().lower()
    else:
        email = (secret("dev_user_email") or "").strip().lower()
        if not email:
            st.error("Brak konfiguracji logowania. Uzupełnij `.streamlit/secrets.toml` (zob. secrets.toml.example).")
            st.stop()

    if auth_enabled and email not in admin_emails():
        with conn.session as session:
            allowed = storage.is_allowed(session, email)
        if not allowed:
            st.error(f"Konto {email} nie ma dostępu do aplikacji. Poproś właściciela o dodanie.")
            st.button("Wyloguj się", on_click=st.logout)
            st.stop()
    return email


@st.cache_data(ttl=600)  # nowe interpretacje z bazy pojawią się najpóźniej po 10 minutach
def load_quotes(_conn) -> dict[str, dict]:
    with _conn.session as session:
        return storage.load_quotes(session)


# Podpowiedzi do typowych błędów połączenia z Supabase. Surowego komunikatu nie pokazujemy
# na ekranie (widzi go każdy, także niezalogowany), trafia tylko do logów aplikacji.
DB_ERROR_HINTS = [
    (("network is unreachable", "could not translate host name", "name or service not known"),
     "Serwer bazy jest nieosiągalny. Na Streamlit Cloud użyj adresu **Session pooler** z Supabase "
     "(`…pooler.supabase.com`), a nie bezpośredniego `db.….supabase.co`."),
    (("tenant or user not found",),
     "Zła nazwa użytkownika. Przy poolerze musi mieć postać `postgres.IDENTYFIKATOR_PROJEKTU`."),
    (("password authentication failed",),
     "Złe hasło do bazy. Jeśli zawiera znaki `@ : / # ? %`, zakoduj je w adresie albo ustaw hasło "
     "z samych liter i cyfr."),
    (("timeout", "timed out", "connection refused"),
     "Baza nie odpowiada. Sprawdź w Supabase, czy projekt nie jest wstrzymany (Paused → Restore)."),
]


def db_error_hint(error: Exception) -> str:
    message = str(error).lower()
    for needles, hint in DB_ERROR_HINTS:
        if any(n in message for n in needles):
            return hint
    return "Sprawdź adres `url` w sekcji `[connections.sql]` w Secrets aplikacji."


@st.cache_resource
def get_connection():
    url = secret("connections", {}).get("sql", {}).get("url") or LOCAL_DB_URL
    # Pooler Supabase zamyka bezczynne połączenia; pre_ping wykrywa je przed użyciem.
    conn = st.connection("sql", type="sql", url=url, pool_pre_ping=True, pool_recycle=300)
    with conn.session as session:
        storage.ensure_schema(session)
    return conn


def connect_or_stop():
    try:
        return get_connection()
    except OperationalError as error:
        logging.getLogger(__name__).error("Błąd połączenia z bazą: %s", error)
        st.title("Myśl dnia")
        st.error("Nie udało się połączyć z bazą danych. " + db_error_hint(error))
        st.caption("Pełny komunikat jest w logach aplikacji (Manage app).")
        st.stop()


def advance(conn, email: str, quote_id: str) -> None:
    with conn.session as session:
        storage.mark_read(session, email, quote_id, datetime.now(TZ))


def save(conn, email: str, quote_id: str) -> None:
    with conn.session as session:
        storage.save_quote(session, email, quote_id, datetime.now(TZ))
    st.toast("Zapisano w schowku")


def unsave(conn, email: str, quote_id: str) -> None:
    with conn.session as session:
        storage.unsave_quote(session, email, quote_id)
    st.toast("Usunięto ze schowka")


def render_saved(conn, email: str, saved_ids: list[str], quotes: dict[str, dict]) -> None:
    saved_ids = [qid for qid in saved_ids if qid in quotes]
    if not saved_ids:
        return
    with st.expander(f"Twój schowek · {len(saved_ids)}"):
        for i, qid in enumerate(saved_ids):
            if i:
                st.divider()
            render_quote(quotes[qid])
            st.button("Usuń ze schowka", key=f"unsave-{qid}", type="tertiary",
                      on_click=unsave, args=(conn, email, qid))


def render_quote(quote: dict) -> None:
    text = html.escape(quote["text"]).replace("\n", "<br>")
    st.markdown(f'<blockquote class="quote">{text}</blockquote>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="attribution"><b>{html.escape(quote["author"])}</b> · '
        f'{html.escape(quote["work"])}, {html.escape(quote["source"])}</div>',
        unsafe_allow_html=True,
    )
    if quote.get("context"):
        st.markdown(
            f'<div class="context-label">Na dziś</div>'
            f'<div class="context">{html.escape(quote["context"])}</div>',
            unsafe_allow_html=True,
        )


def add_user(conn) -> None:
    email = normalize_email(st.session_state.new_email)
    if email is None:
        st.session_state.admin_error = "To nie wygląda na adres e-mail."
        return
    with conn.session as session:
        storage.add_allowed(session, email, datetime.now(TZ))
    st.session_state.new_email = ""
    st.session_state.admin_error = None
    st.toast(f"Dodano {email}")


def remove_user(conn, email: str) -> None:
    with conn.session as session:
        storage.remove_allowed(session, email)
    st.toast(f"Usunięto dostęp: {email}")


def render_admin_panel(conn, admin_email: str) -> None:
    with st.expander("Panel administratora — kto ma dostęp"):
        with conn.session as session:
            users = storage.list_allowed(session)
            admin_reads = storage.count_reads(session, admin_email)

        st.caption("Wpisz adres konta Google osoby, której chcesz dać dostęp.")
        st.text_input("E-mail", key="new_email", placeholder="imie@gmail.com", label_visibility="collapsed")
        st.button("Dodaj osobę", on_click=add_user, args=(conn,), width="stretch")
        if st.session_state.get("admin_error"):
            st.error(st.session_state.admin_error)

        st.markdown(f"**{admin_email}** — administrator · przeczytane: {admin_reads}")
        if not users:
            st.caption("Nikt poza administratorem nie ma jeszcze dostępu.")
        for user_email, count in users:
            left, right = st.columns([3, 1], vertical_alignment="center")
            left.markdown(f"{user_email} · przeczytane: {count}")
            right.button("Usuń", key=f"remove-{user_email}", on_click=remove_user, args=(conn, user_email))


conn = connect_or_stop()
email = current_user_email(conn)
quotes = load_quotes(conn)
if not quotes:
    st.warning("Baza nie zawiera jeszcze cytatów. Wgraj je skryptem `scripts/sync_quotes.py`.")
    st.stop()

with conn.session as session:
    reads = storage.load_reads(session, email)
    saved_ids = storage.load_saved(session, email)
read_ids = {qid for qid, _ in reads}
order = reading_order(quotes.keys(), email)
today = datetime.now(TZ).date()

current_id = todays_quote_id(reads, today, set(quotes))
if current_id is None:
    current_id = next_unread(order, read_ids)
    if current_id:
        advance(conn, email, current_id)
        read_ids.add(current_id)

st.markdown(f'<div class="date">{polish_date(today).capitalize()}</div>', unsafe_allow_html=True)

if current_id is None:
    st.success("Wszystkie myśli z kolekcji są już przeczytane. Gratulacje!")
else:
    render_quote(quotes[current_id])
    upcoming = next_unread(order, read_ids)
    st.button(
        "Następna myśl →",
        type="primary",
        width="stretch",
        disabled=upcoming is None,
        on_click=advance,
        args=(conn, email, upcoming),
    )
    if current_id in saved_ids:
        st.button("★ Zapisane w schowku", key="toggle-save", width="stretch",
                  on_click=unsave, args=(conn, email, current_id))
    else:
        st.button("☆ Zapisz w schowku", key="toggle-save", width="stretch",
                  on_click=save, args=(conn, email, current_id))

done = len(read_ids & set(quotes))
total = len(quotes)
st.progress(done / total, text=f"Przeczytane: {done} z {total} · zostało {total - done} {days_word(total - done)}")

render_saved(conn, email, saved_ids, quotes)

if email in admin_emails():
    render_admin_panel(conn, email)

if secret("auth") is not None:
    st.button("Wyloguj się", type="tertiary", on_click=st.logout)
