"""Buduje data/quotes.json z tekstów źródłowych w data/raw/.

- Marek Aureliusz: czysty TXT z Wolnych Lektur, jeden numerowany ustęp = jedna myśl.
- Seneka: PDF „Myśli”, jeden akapit = jedna myśl.
"""

import json
import re
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "quotes.json"

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]

# Notatki miejsca pisania na końcu Ksiąg I i II — nie są częścią myśli.
MARCUS_PLACE_NOTES = {"Wśród Kwadów nad Granem", "W Karnuntum"}

SENECA_CHAPTERS = [
    "O opatrzności",
    "O niezłomności mędrca",
    "O gniewie",
    "O pocieszeniu do Marcji",
    "O życiu szczęśliwym",
    "O bezczynności",
    "O spokoju ducha",
    "O krótkości życia",
    "O pocieszeniu do Polibiusza",
    "O pocieszeniu do matki Helwii",
    "O dobrodziejstwach",
    "O łagodności",
    "Listy moralne do Lucyliusza",
    "O zjawiskach natury",
    "Udynienie boskiego Klaudiusza",
    "Herkules szalejący",
    "Trojanki",
    "Medea",
    "Fedra",
    "Król Edyp",
    "Agamemnon",
    "Tiestes",
    "Herkules na Ecie",
    "Fenicjanki",
    "Oktawia",
]

# Geometria PDF-a Seneki (punkty): pełny wiersz justowany kończy się ok. x=500–527.
PARA_GAP = 12.0  # odstęp między wierszami większy niż zwykłe ~6 pt = nowy akapit
SHORT_LINE_X1 = 470.0  # wiersz kończący się wcześniej = ostatni wiersz akapitu
HEADING_X0 = 150.0  # wyśrodkowane numery stron
HEADING_RE = re.compile(r"^(\d+)\.\s+[A-ZĄĆĘŁŃÓŚŹŻ”\s]+$")  # np. „3. O GNIEWIE”


def extract_marcus() -> list[dict]:
    text = (RAW / "wl" / "rozmyslania.txt").read_text(encoding="utf-8")
    body = text.split("Księga I\n", 1)[1]
    body = body.split("\n-----\n", 1)[0]
    books = re.split(r"^Księga ([IVX]+)$", "Księga I\n" + body, flags=re.M)[1:]

    quotes = []
    for roman, content in zip(books[0::2], books[1::2]):
        book = ROMAN.index(roman) + 1
        if book == 1:
            continue
        sections: dict[int, list[str]] = {}
        current = None
        for para in (p.strip() for p in content.split("\n\n")):
            if not para or para in MARCUS_PLACE_NOTES:
                continue
            m = re.match(r"^(\d+)\.\s+(.*)$", para, flags=re.S)
            if m:
                current = int(m.group(1))
                sections[current] = [m.group(2)]
            elif current is not None:
                # Cytaty wierszowane i dalsze akapity tego samego ustępu.
                sections[current].append(para)
        for num, parts in sections.items():
            quotes.append(
                {
                    "id": f"ma-{book:02d}-{num:02d}",
                    "author": "Marek Aureliusz",
                    "work": "Rozmyślania",
                    "source": f"Księga {roman}, {num}",
                    "text": "\n".join(parts),
                    "context": None,
                }
            )
    return quotes


def join_lines(lines: list[str]) -> str:
    out = ""
    for line in lines:
        if out.endswith("-") and not out.endswith(" -"):
            out = out[:-1] + line  # przeniesienie wyrazu
        elif out:
            out += " " + line
        else:
            out = line
    return re.sub(r"\s+", " ", out).strip()


def extract_seneca() -> list[dict]:
    doc = pymupdf.open(RAW / "seneka-mysli.pdf")
    paragraphs: list[tuple[int, str]] = []  # (numer rozdziału, tekst)
    chapter = 0
    current: list[str] = []
    prev_bottom = None

    def flush():
        if current and chapter:
            paragraphs.append((chapter, join_lines(current)))
        current.clear()

    for page in doc.pages(2):  # strony 1–2 to tytuł i spis treści
        prev_bottom = None
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                text = "".join(s["text"] for s in line["spans"]).strip()
                if not text:
                    continue
                x0, y0, x1, y1 = line["bbox"]
                heading = HEADING_RE.match(text)
                if heading or text == "KONIEC" or (x0 > HEADING_X0 and text.isdigit()):
                    flush()
                    if heading:
                        chapter = int(heading.group(1))
                    prev_bottom = None
                    continue
                if prev_bottom is not None and y0 - prev_bottom > PARA_GAP:
                    flush()
                current.append(text)
                prev_bottom = y1
                if x1 < SHORT_LINE_X1:
                    flush()
    flush()

    quotes = []
    counters: dict[int, int] = {}
    for chap, text in paragraphs:
        counters[chap] = counters.get(chap, 0) + 1
        quotes.append(
            {
                "id": f"sen-{chap:02d}-{counters[chap]:03d}",
                "author": "Seneka",
                "work": "Myśli",
                "source": SENECA_CHAPTERS[chap - 1],
                "text": text,
                "context": None,
            }
        )
    return quotes


def main():
    marcus = extract_marcus()
    seneca = extract_seneca()
    quotes = marcus + seneca
    OUT.write_text(json.dumps(quotes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Marek Aureliusz: {len(marcus)}, Seneka: {len(seneca)}, razem: {len(quotes)} → {OUT}")


if __name__ == "__main__":
    main()
