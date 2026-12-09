"""Probability draw of alignment-word papers in the original general-AI frame."""

import argparse
import csv
import hashlib
import re
import sqlite3
from pathlib import Path

from baseline import CATEGORIES, ROOT
from rules import NAMED, norm

# Match morphological variants including misalignment and alignment-based.
WORD = re.compile(r"\b(?:mis[\s-]?)?align(?:s|ed|ing|ments?)?\b", re.I)
SALT = "alignment-word-audit-v1:"
PER_STRATUM = 32
DRAW = ROOT / "data/alignment_word_draw.csv"


def draw(db, output):
    groups = {"named_phrase": [], "other_variant": []}
    sql = """SELECT id, venue, month, title, abstract FROM papers
             WHERE source='arxiv' AND month BETWEEN '2021-11' AND '2026-10'"""
    crosslisted_matches = 0
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as con:
        for pid, venue, month, title, abstract in con.execute(sql):
            categories = venue.split()
            category = categories[0]
            if CATEGORIES.isdisjoint(categories):
                continue
            text = title + ". " + abstract
            if not WORD.search(norm(text)):
                continue
            if category not in CATEGORIES:
                crosslisted_matches += 1
                continue
            stratum = "named_phrase" if NAMED.search(norm(text)) else "other_variant"
            order = hashlib.sha256((SALT + pid).encode()).hexdigest()
            groups[stratum].append((order, pid, category, month, title, abstract))
    print(
        "Additional cross-listed word matches outside the primary-category frame:",
        crosslisted_matches,
    )
    with output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            [
                "paper_id",
                "stratum",
                "N_h",
                "n_h",
                "category",
                "month",
                "title",
                "abstract",
            ]
        )
        for h, items in groups.items():
            n = min(PER_STRATUM, len(items))
            for _, pid, *fields in sorted(items)[:n]:
                writer.writerow(["arxiv:" + pid, h, len(items), n, *fields])
            print(h, n, "of", len(items))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("catalog", type=Path)
    p.add_argument("--out", type=Path, default=DRAW)
    args = p.parse_args()
    draw(args.catalog, args.out)
