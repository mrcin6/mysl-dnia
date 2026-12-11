# Daily Stoic — myśl dnia (Seneka i Marek Aureliusz)

Aplikacja Streamlit, mobile first, cały interfejs po polsku. Codziennie pokazuje jedną myśl stoika z gotową interpretacją, śledzi postęp czytania i nigdy nie powtarza przeczytanej myśli. Docelowo korzysta z niej kilka osób z rodziny, każda na własnym koncie.

## Architektura (ustalona)

- **Hosting:** Streamlit Community Cloud z **publicznego** repo na GitHubie (darmowy plan pozwala tylko na jedną prywatną aplikację). Teksty Seneki są chronione prawem autorskim, dlatego **nie ma ich w repo**: `data/quotes.json` jest w `.gitignore`, a cytaty trafiają do bazy w Supabase. Treść widzą tylko zalogowane osoby z listy dostępu. Nigdy nie commituj tekstów cytatów, `.env` ani `.streamlit/secrets.toml`.
- **Logowanie:** wbudowane `st.login()` / `st.user` (konto Google).
- **Dostęp:** administratorzy są wpisani w `st.secrets["admin_emails"]`; zawsze mają dostęp i widzą na dole ekranu panel, w którym dodają i usuwają pozostałe osoby. Lista tych osób jest w bazie, w tabeli `allowed_users(email, added_at)`. Usunięcie osoby odbiera jej dostęp, ale zostawia jej postęp w `reads`.
- **Postęp:** Postgres w Supabase przez `st.connection("sql")`. Tabela postępu:
  ```sql
  reads(user_email text, quote_id text, read_at timestamptz,
        primary key (user_email, quote_id))
  ```
- **Cytaty:** źródłem prawdy jest lokalny plik `data/quotes.json` (poza repo). Skrypt `scripts/sync_quotes.py` wgrywa go do tabeli `quotes` w bazie, a aplikacja czyta cytaty z bazy (cache 10 minut). Interpretacje Gemini są generowane **offline** i zapisywane w polu `context`. Aplikacja w trakcie działania nie wywołuje Gemini.
- **RLS:** w Postgresie `ensure_schema` włącza Row Level Security bez reguł na wszystkich tabelach, żeby REST API Supabase nie udostępniało danych. Aplikacja łączy się bezpośrednio jako właściciel tabel, więc RLS jej nie ogranicza.

## Logika „myśli dnia”

- Każdy użytkownik ma własną losową kolejność cytatów: `random.Random(user_email).shuffle(ids)`. Kolejność jest deterministyczna i nigdzie nie jest zapisywana.
- **Myśl dnia:** jeśli użytkownik ma dziś (strefa Europe/Warsaw) jakiś wpis w `reads`, pokazujemy ostatni z dzisiejszych, czyli ten, na którym użytkownik skończył czytać. W przeciwnym razie bierzemy pierwszy nieprzeczytany cytat z jego kolejki i zapisujemy go w `reads`.
- **„Następna myśl”:** bierze kolejny nieprzeczytany cytat z kolejki i zapisuje go w `reads`. Jutro aplikacja pokaże następny po nim.
- **Postęp:** `len(reads) / len(quotes)`; liczba nieprzeczytanych to liczba pozostałych dni.
- **Schowek:** przycisk „☆ Zapisz w schowku” pod myślą zapisuje ją w tabeli `saved(user_email, quote_id, saved_at)`; ponowne kliknięcie („★ Zapisane w schowku”) usuwa. Zapisane myśli (od najnowszej) są w rozwijanej sekcji „Twój schowek” pod paskiem postępu, widocznej, gdy schowek nie jest pusty. Schowek nie wpływa na kolejkę ani postęp.
- Push notifications nie wchodzą do MVP.

## Format `data/quotes.json`

```json
{ "id": "ma-04-03", "author": "Marek Aureliusz", "work": "Rozmyślania",
  "source": "Księga IV, 3", "text": "...", "context": null }
```
- `context` pozostaje `null`, dopóki skrypt Gemini go nie uzupełni.
- **Identyfikatory muszą być stabilne.** Na `id` opiera się tabela `reads`, a numeracja Seneki (`sen-RR-NNN`) wynika z podziału na akapity. Po uruchomieniu aplikacji nie wolno ponownie uruchamiać ekstrakcji ze zmienioną heurystyką, bo przesunęłyby się identyfikatory. Poprawki tekstu wprowadzamy bezpośrednio w `quotes.json`.

## Źródła tekstów

- **Marek Aureliusz, *Rozmyślania*** (przekład M. Reitera, domena publiczna): czysty TXT z Wolnych Lektur (`data/raw/wl/rozmyslania.txt`). Nie używamy PDF-a, bo ma zepsute kodowanie znaków i brakuje w nim numerów myśli. Jedna myśl to jeden numerowany ustęp. **Księga I jest pominięta** (to lista podziękowań).
- **Seneka, *Myśli*** (antologia fragmentów z 25 dzieł, tekst chroniony): `data/raw/seneka-mysli.pdf`. Jedna myśl to jeden akapit. Źródło podajemy jako tytuł rozdziału, np. „O gniewie”, „Listy moralne do Lucyliusza”, „Fedra”.
- Decyzja właściciela: zostawiamy **wszystkie** fragmenty, także te o samobójstwie, kwestie postaci z tragedii i fragmenty, które dziś mogą źle brzmieć. Niczego nie filtrujemy.
- `data/raw/` i `data/quotes.json` są w `.gitignore`; teksty trafiają tylko do bazy.

## Struktura

- `app.py`: interfejs Streamlit (logowanie, ekran myśli dnia)
- `core.py`: logika wyboru myśli, bez zależności od Streamlit
- `storage.py`: tabele `quotes`, `reads`, `allowed_users`, `saved`; ten sam SQL działa w SQLite (lokalnie, `data/local.db`) i w Postgresie (Supabase)
- `.streamlit/secrets.toml.example`: wzór konfiguracji (lista dostępu, baza, logowanie Google); lokalnie bez sekcji `[auth]` aplikacja działa jako `dev_user_email`
- `tests/`: testy (`.venv/bin/python -m pytest`)
- `scripts/extract_quotes.py`: buduje `data/quotes.json` ze źródeł w `data/raw/`
- `scripts/generate_context.py`: dopisuje interpretacje Gemini do pola `context`
- `scripts/sync_quotes.py`: wgrywa `data/quotes.json` do bazy wskazanej w `.streamlit/secrets.toml` (bez wpisu: lokalne `data/local.db`)
- `prompts.py`: prompty Gemini

## Komendy

- Środowisko: `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt` (`requirements.txt` instaluje Streamlit Cloud; `requirements-dev.txt` dodaje narzędzia do skryptów)
- Ekstrakcja cytatów: `.venv/bin/python scripts/extract_quotes.py`
- Interpretacje Gemini: `.venv/bin/python scripts/generate_context.py [--limit N] [--dry-run]`. Przetwarza tylko myśli z `context == null` i zapisuje wynik po każdej paczce, więc po przerwaniu można go uruchomić ponownie. Model ustawia się zmienną `GEMINI_MODEL` w `.env`.
  - Darmowy plan Gemini pozwala na 20 zapytań dziennie, czyli około 300 myśli przy paczkach po 15. Interpretacje generujemy więc w kilku dziennych sesjach. Po wyczerpaniu limitu skrypt sam się zatrzymuje i zapisuje postęp.
- Wgranie cytatów do bazy (po każdej porcji nowych interpretacji): `.venv/bin/python scripts/sync_quotes.py`
- Uruchomienie aplikacji: `.venv/bin/streamlit run app.py`
