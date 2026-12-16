"""Check that every passage in data/kb.json appears on the page it cites.

PDF sources: the text of the cited PDF page (pypdf). The SHA web page: the visible text of the
saved HTML snapshot. Both sides are normalised first (Unicode NFKC, straight quotes, bullets
removed, whitespace collapsed). Each line of a passage must appear on the page; a line also
passes with all whitespace removed, to cover words split in the PDF text layer (reported as
"spacing"). The printed page label must appear on the PDF page, and pdf_page must agree with
the source's printed-to-PDF page offset.

    python scripts/verify_kb.py          exit status 0 when every passage passes, 2 when the source files are missing
"""

import html
import json
import logging
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
ROMAN = {r: i for i, r in enumerate("i ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi xvii xviii xix xx".split(), 1)}
QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})
readers = {}


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(QUOTES)
    return re.sub(r"\s+", " ", re.sub(r"[•▪●◦‣⁃]", " ", text)).strip()


def squash(text: str) -> str:
    return normalise(text).replace(" ", "")


def page_text(path: Path, number) -> str:
    if path.suffix == ".pdf":
        reader = readers.setdefault(path, PdfReader(str(path)))
        return reader.pages[number - 1].extract_text() or ""
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", path.read_text(encoding="utf-8"))
    return html.unescape(re.sub(r"<[^>]+>", " ", raw))


def expected_pdf_page(printed: str, src: dict):
    if printed.isdigit():
        return int(printed) + src.get("printed_to_pdf_offset", 0)
    if printed.lower() in ROMAN and "roman_to_pdf_offset" in src:
        return ROMAN[printed.lower()] + src["roman_to_pdf_offset"]


def check(p: dict, src: dict) -> dict:
    path = ROOT / src["file"]
    problems = []
    if path.suffix == ".pdf":
        expected = expected_pdf_page(p["page"], src)
        if expected != p["pdf_page"]:
            problems.append(f"pdf_page {p['pdf_page']} does not match printed page {p['page']} (expected {expected})")
    text = page_text(path, p.get("pdf_page"))
    if path.suffix == ".pdf" and not re.search(rf"(?<![0-9a-z]){re.escape(p['page'])}(?![0-9])", text.lower()):
        problems.append(f"printed page label '{p['page']}' not found on PDF page {p['pdf_page']}")

    page, squashed = normalise(text), squash(text)
    lines = [ln for ln in p["text"].split("\n") if ln.strip()]
    spacing = sum(normalise(ln) not in page and squash(ln) in squashed for ln in lines)
    problems += [f"not found: {ln[:90]!r}" for ln in lines if normalise(ln) not in page and squash(ln) not in squashed]
    return {"ok": not problems, "lines": len(lines), "spacing": spacing,
            "contiguous": normalise(p["text"].replace("\n", " ")) in page, "problems": problems}


def main() -> int:
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    kb = json.loads((Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "kb.json").read_text(encoding="utf-8"))
    missing = [v["file"] for v in kb["metadata"]["sources"].values() if not (ROOT / v["file"]).exists()]
    if missing:
        print("Source documents not found: " + ", ".join(missing))
        print("They are not included in the zip. LICENSES.md gives the download link for each one; save them in sources/ and run this check again.")
        return 2
    passed = 0
    for p in kb["passages"]:
        r = check(p, kb["metadata"]["sources"][p["source"]])
        passed += r["ok"]
        notes = ([f"{r['spacing']} line(s) spacing"] if r["spacing"] else []) + (["lines not contiguous"] if r["lines"] > 1 and not r["contiguous"] else [])
        where = f"{p['source']} p.{p['page']}" if p["page"] else p["source"]
        print(f"{'PASS' if r['ok'] else 'FAIL'}  {p['id']:<14} {where:<34} {r['lines']} line(s)" + (f"  [{'; '.join(notes)}]" if notes else ""))
        for msg in r["problems"]:
            print(f"      {msg}")
    topics = Counter(p["topic"] for p in kb["passages"])
    print("\nPassages per topic: " + ", ".join(f"{t} {n}" for t, n in sorted(topics.items())))
    print(f"Result: {passed}/{len(kb['passages'])} passed")
    return 0 if passed == len(kb["passages"]) else 1


if __name__ == "__main__":
    sys.exit(main())
