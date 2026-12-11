"""Plan a disjoint follow-up in the high-variance stratum. Offline only."""

import argparse, csv, json, sqlite3
from pathlib import Path
from alignment_word_audit import CATEGORIES, WORD, NAMED, norm, DRAW
from alignment_word_collect import CURRENT
from alignment_word_confirm import FROZEN
from fulltext_sources import digest
from alignment_word_judge import csvdata

SALT = "alignment-word-holdout-v1:"
SIZE = 1059


def read_ids(path):
    with path.open() as f:
        return {r["paper_id"] for r in csv.DictReader(f)}


def freeze(catalog, dest):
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
            if WORD.search(text) and not NAMED.search(text):
                group.append(
                    dict(
                        paper_id="arxiv:" + pid,
                        stratum="other_variant",
                        category=category,
                        month=month,
                        title=title,
                        abstract=abstract,
                    )
                )
    pool = [r for r in group if r["paper_id"] not in excluded]
    if (
        len(group) != 43298
        or len(pool) != 43010
        or len({r["paper_id"] for r in pool}) != len(pool)
    ):
        raise ValueError("Catalog changed")
    draw = sorted(pool, key=lambda r: digest((SALT + r["paper_id"]).encode()))[:SIZE]
    for row in draw:
        row.update(N_h=len(pool), n_h=SIZE)
    fields = [
        "paper_id",
        "stratum",
        "N_h",
        "n_h",
        "category",
        "month",
        "title",
        "abstract",
    ]
    body = csvdata(draw, fields)
    plan = dict(
        salt=SALT,
        draw_sha256=digest(body.encode()),
        stratum="other_variant",
        population=len(pool),
        excluded=len(group) - len(pool),
        n=SIZE,
        questions_sha256=digest(
            json.dumps(CURRENT, sort_keys=True, ensure_ascii=False).encode()
        ),
        endpoint="Two-sided test of equal parameter and runtime totals at 0.05, paired by paper. Both scope scores and each positive focus score require >=0.50. Include both and neither. Estimate only the residual broad stratum. Report gap and 95% sampling interval regardless of sign. No interim stopping for significance.",
        missing="Retry failed papers without replacement. If incomplete, report missing counts and bounds. Reserve confirmatory interpretation for complete scoring.",
        rationale="Sample size motivated by exploratory precision planning after inspecting the first draw. This disjoint test is separate from the original estimate.",
    )
    dest.mkdir(exist_ok=True, parents=True)
    for name, value in [
        ("draw.csv", body),
        ("design.json", json.dumps(plan, indent=2) + "\n"),
    ]:
        path = dest / name
        if path.exists() and path.read_text() != value:
            raise ValueError("Refuse to replace frozen extension")
        path.write_text(value)
    print(len(draw), plan["draw_sha256"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("catalog", type=Path)
    p.add_argument(
        "--dest", type=Path, default=FROZEN.parent / "alignment-word-holdout"
    )
    args = p.parse_args()
    freeze(args.catalog, args.dest)
