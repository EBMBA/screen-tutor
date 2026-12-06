"""Turns an app's PDF manual into plain-text files Claude can search (Grep) and read.

One folder per manual, one file per section of the PDF's outline, with a
"[p. N]" marker before each page so answers can point to the page.
"""

import json
import re
from pathlib import Path

from Foundation import NSURL
from Quartz import PDFDocument

CACHE = Path.home() / "Library" / "Caches" / "screen-tutor" / "manuals"


def _safe(name: str) -> str:
    return re.sub(r"[^\w\- ]+", "", name).strip()[:60] or "section"


def _starts(doc) -> list[tuple[int, str, str]]:
    """(first page index, chapter, section) for the outline's first two levels."""
    starts = []
    root = doc.outlineRoot()
    for i in range(root.numberOfChildren() if root else 0):
        chapter = root.childAtIndex_(i)
        if chapter.destination() is None:
            continue
        name = f"{i:02d} {_safe(chapter.label())}"
        starts.append((doc.indexForPage_(chapter.destination().page()), name, "00 Intro"))
        for j in range(chapter.numberOfChildren()):
            section = chapter.childAtIndex_(j)
            if section.destination() is not None:
                starts.append((doc.indexForPage_(section.destination().page()), name,
                               f"{j + 1:02d} {_safe(section.label())}"))
    return sorted(starts) or [(0, "00 Manual", "00 All")]


def extract(pdf: Path, out: Path) -> int:
    """Writes the manual as text files under `out`; returns the number of pages."""
    doc = PDFDocument.alloc().initWithURL_(NSURL.fileURLWithPath_(str(pdf)))
    if doc is None:
        raise RuntimeError(f"PDF illisible : {pdf}")
    starts = _starts(doc)
    pages = doc.pageCount()
    for k, (first, chapter, section) in enumerate(starts):
        last = starts[k + 1][0] if k + 1 < len(starts) else pages
        if last <= first:
            continue
        folder = out / chapter
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / f"{section}.txt").open("w") as f:
            for index in range(first, last):
                f.write(f"\n[p. {index + 1}]\n{doc.pageAtIndex_(index).string() or ''}\n")
    return pages


def ensure_manual(name: str, pdf: str) -> Path | None:
    """Text version of the manual, extracted once and refreshed when the PDF changes."""
    source = Path(pdf)
    if not source.exists():
        return None
    out = CACHE / name
    stamp = {"source": str(source), "size": source.stat().st_size, "mtime": source.stat().st_mtime}
    marker = out / ".extracted.json"
    if marker.exists() and json.loads(marker.read_text()) == stamp:
        return out
    pages = extract(source, out)
    marker.write_text(json.dumps(stamp))
    print(f"[manuel] {name} : {pages} pages converties en texte")
    return out
