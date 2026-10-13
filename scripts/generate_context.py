"""Dopisuje interpretacje Gemini do pola `context` w data/quotes.json.

Przetwarza tylko myśli z `context == null`, w paczkach, i zapisuje plik po każdej
paczce — przerwany skrypt można bezpiecznie uruchomić ponownie.

Przykłady:
  .venv/bin/python scripts/generate_context.py --limit 10   # próbka
  .venv/bin/python scripts/generate_context.py              # całość
  .venv/bin/python scripts/generate_context.py --dry-run    # pokaż prompt, bez API
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from prompts import CONTEXT_SYSTEM_INSTRUCTION, build_batch_prompt  # noqa: E402

QUOTES = ROOT / "data" / "quotes.json"
DEFAULT_MODEL = "gemini-3.8-flash"
MAX_RETRIES = 5


class Commentary(BaseModel):
    id: str
    context: str


def save(quotes: list[dict]) -> None:
    tmp = QUOTES.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(quotes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(QUOTES)


def generate(client: genai.Client, model: str, batch: list[dict]) -> dict[str, str]:
    config = types.GenerateContentConfig(
        system_instruction=CONTEXT_SYSTEM_INSTRUCTION,
        response_mime_type="application/json",
        response_schema=list[Commentary],
        temperature=0.7,
    )
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.models.generate_content(
                model=model, contents=build_batch_prompt(batch), config=config
            )
            return {c.id: c.context.strip() for c in response.parsed}
        except Exception as e:  # limity API, chwilowe błędy sieci, niepoprawny JSON
            if isinstance(e, errors.ClientError) and e.code == 429 and "PerDay" in str(e):
                sys.exit("Wyczerpany dzienny limit zapytań Gemini. Postęp zapisany — uruchom ponownie jutro.")
            permanent = isinstance(e, errors.ClientError) and e.code != 429
            if permanent or attempt == MAX_RETRIES:
                raise
            wait = 2**attempt * 5
            print(f"  błąd ({e.__class__.__name__}: {e}); ponowna próba za {wait} s")
            time.sleep(wait)
    return {}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, help="przetwórz najwyżej tyle myśli")
    parser.add_argument("--batch-size", type=int, default=15)
    parser.add_argument("--model", default=os.getenv("GEMINI_MODEL", DEFAULT_MODEL))
    parser.add_argument("--dry-run", action="store_true", help="wypisz prompt pierwszej paczki i zakończ")
    args = parser.parse_args()

    quotes = json.loads(QUOTES.read_text(encoding="utf-8"))
    todo = [q for q in quotes if not q.get("context")]
    if args.limit:
        todo = todo[: args.limit]
    print(f"Do przetworzenia: {len(todo)} z {len(quotes)} myśli (model: {args.model})")
    if not todo:
        return

    batches = [todo[i : i + args.batch_size] for i in range(0, len(todo), args.batch_size)]
    if args.dry_run:
        print("\n--- system ---\n" + CONTEXT_SYSTEM_INSTRUCTION)
        print("--- prompt ---\n" + build_batch_prompt(batches[0]))
        return

    load_dotenv(ROOT / ".env")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        sys.exit("Brak GEMINI_API_KEY w .env")
    client = genai.Client(api_key=api_key)

    by_id = {q["id"]: q for q in quotes}
    done = 0
    for n, batch in enumerate(batches, 1):
        results = generate(client, args.model, batch)
        missing = [q["id"] for q in batch if not results.get(q["id"])]
        for q in batch:
            if results.get(q["id"]):
                by_id[q["id"]]["context"] = results[q["id"]]
                done += 1
        save(quotes)
        note = f", pominięte (spróbuj ponownie później): {missing}" if missing else ""
        print(f"Paczka {n}/{len(batches)}: gotowe {done}/{len(todo)}{note}")


if __name__ == "__main__":
    main()
