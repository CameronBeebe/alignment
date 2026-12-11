"""Freeze the fresh replication before either judge sees outcomes."""

import argparse, csv, json, sqlite3
from pathlib import Path
from alignment_word_extension import (
    read_ids,
    DRAW,
    FROZEN,
    WORD,
    NAMED,
    CATEGORIES,
    norm,
    CURRENT,
    digest,
    csvdata,
)
import alignment_word_judge as audit
from master_jev import MODEL

BASE = Path(__file__).resolve().parent
DATA = BASE / "data/alignment-word-expansion"
WORK = BASE / "cache/alignment-word-holdout"
OUT = BASE / "results/alignment-word-expansion"
BROAD = FROZEN.parent / "alignment-word-holdout"
SALT = "alignment-word-fresh-phrase-v1:"
SIZES = {"named_phrase": 512, "other_variant": 1059}
POPS = {"named_phrase": 3848, "other_variant": 43010}
CORE = {"named_phrase": 240, "other_variant": 600}


def signature(d):
    return digest(json.dumps(d, sort_keys=True, ensure_ascii=False).encode())


def plan(catalog):
    excluded = read_ids(DRAW) | read_ids(FROZEN / "draw.csv")
    sql = """SELECT id, venue, month, title, abstract FROM papers
        WHERE source='arxiv' AND month BETWEEN '2021-11' AND '2026-10'"""
    group = []
    with sqlite3.connect(catalog.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for pid, venue, month, title, abstract in db.execute(sql):
            category = venue.split()[0]
            if category not in CATEGORIES:
                continue
            text = norm(title + ". " + abstract)
            if WORD.search(text) and NAMED.search(text):
                group.append(
                    dict(
                        paper_id="arxiv:" + pid,
                        stratum="named_phrase",
                        category=category,
                        month=month,
                        title=title,
                        abstract=abstract,
                        N_h=3848,
                        n_h=512,
                    )
                )
    pool = [r for r in group if r["paper_id"] not in excluded]
    if len(group) != 4133 or len(pool) != 3848:
        raise ValueError("Catalog changed")
    named = sorted(pool, key=lambda r: digest((SALT + r["paper_id"]).encode()))[:512]
    with (BROAD / "draw.csv").open() as f:
        reader = csv.DictReader(f)
        broad = list(reader)
        fields = reader.fieldnames
    original = json.loads((BROAD / "design.json").read_text())
    if (
        digest((BROAD / "draw.csv").read_bytes()) != original["draw_sha256"]
        or signature(CURRENT) != original["questions_sha256"]
    ):
        raise ValueError("Holdout design changed")
    body = csvdata(named + broad, fields)
    design = dict(
        salt=SALT,
        draw_sha256=digest(body.encode()),
        sizes=SIZES,
        frame=POPS,
        core=CORE,
        questions_sha256=signature(CURRENT),
        qwen_rubric_sha256=signature(audit.RUBRIC),
        models=[MODEL, audit.QWEN],
        new_caps_usd=dict(jev=3.25, qwen=5.4),
        primary=original["endpoint"],
        missing=original["missing"],
        secondary="Both models read the same new papers. Preserve the Jev broad-only test separately. For the residual two-stratum population compare each model's weighted parameter and runtime shares among its own eligible set and estimate their paired gap difference. Also report shared-scope estimates, positive agreement and adverse per-paper choices. No model sees the other model's scores. No testing of interim labels.",
        completion="Target all 1571 pairs. Collect first 240 named and first 600 other IDs by within-stratum random rank as a budget fallback. If full Qwen coverage fails, use only the complete fixed core for its estimates. Do not select by scores or replace missing IDs.",
    )
    DATA.mkdir(exist_ok=True)
    for name, value in [
        ("draw.csv", body),
        ("design.json", json.dumps(design, indent=2) + "\n"),
    ]:
        p = DATA / name
        if p.exists() and p.read_text() != value:
            raise ValueError("Frozen design changed")
        p.write_text(value)
    print(len(verify()), design["draw_sha256"])


def verify():
    dest = DATA / "draw.csv"
    cfg = json.loads((DATA / "design.json").read_text())
    if (
        digest(dest.read_bytes()) != cfg["draw_sha256"]
        or cfg["questions_sha256"] != signature(CURRENT)
        or cfg["qwen_rubric_sha256"] != signature(audit.RUBRIC)
        or cfg["models"] != [MODEL, audit.QWEN]
    ):
        raise ValueError("Draw or rubric changed")
    with dest.open() as f:
        rows = list(csv.DictReader(f))
    ids = {r["paper_id"] for r in rows}
    if (
        len(rows) != 1571
        or len(ids) != len(rows)
        or ids & (read_ids(DRAW) | read_ids(FROZEN / "draw.csv"))
    ):
        raise ValueError("Draw overlap")
    if {r["paper_id"] for r in rows if r["stratum"] == "other_variant"} != read_ids(
        BROAD / "draw.csv"
    ):
        raise ValueError("Holdout changed")
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("catalog", type=Path)
    plan(p.parse_args().catalog)
