"""Resume the frozen 512-paper study. No scoring unless --run is supplied."""

import argparse
import fcntl
import json
import os
from shutil import copyfile

import pandas as pd
import requests

from alignment_word_collect import CURRENT, SCORES, collect, score
from alignment_word_influence import influence
from alignment_word_report import render
from alignment_word_results import current_summary
from fulltext_sources import digest, local_name
from master_jev import MODEL
from semantic_map import ROOT

WORK = ROOT / "cache/alignment-word-confirmatory"
FROZEN = ROOT / "data/alignment-word-confirmatory"
DOMAIN = "substantive_and_self_framed"


def validate(work):
    path = work / "draw.csv"
    design = json.loads((work / "design.json").read_text())
    questions = json.dumps(CURRENT, sort_keys=True, ensure_ascii=False).encode()
    if digest(path.read_bytes()) != design["draw_sha256"] or (
        digest(questions) != design["questions_sha256"] or len(CURRENT) != 69
    ):
        raise ValueError("Frozen draw or instrument changed")
    df = pd.read_csv(path)
    if (
        len(df) != 512
        or df.paper_id.nunique() != 512
        or df.groupby("stratum").size().to_dict()
        != dict.fromkeys(design["frame_sizes"], 256)
        or not df.N_h.eq(df.stratum.map(design["frame_sizes"])).all()
        or not df.n_h.eq(256).all()
    ):
        raise ValueError("Invalid sample design")
    pilot = pd.read_csv(SCORES).set_index("paper_id")
    if df.paper_id.isin(pilot.index).sum() != design["pilot_overlap"]:
        raise ValueError("Pilot overlap changed")
    verified = {}
    for pid in df.paper_id:
        body = work / "texts" / (local_name(pid) + ".txt")
        meta = body.with_suffix(".json")
        if not body.exists() or not meta.exists():
            continue
        record = json.loads(meta.read_text())
        if "error" in record:
            continue
        if (
            record["paper_id"] != pid
            or digest(body.read_bytes()) != record["text_sha256"]
            or record["pages"] < 1
        ):
            raise ValueError(f"Invalid cached text for {pid}")
        if pid in pilot.index and any(
            record[k] != pilot.loc[pid, k] for k in ("text_sha256", "pdf_sha256")
        ):
            raise ValueError(f"Pilot edition changed for {pid}")
        verified[pid] = record
    print(
        f"Verified {len(verified)}/512 texts, {sum(r['pages'] for r in verified.values())} pages. "
        f"{len(list((work / 'jev').glob('*.json')))} cached Jev files.",
        flush=True,
    )
    return df, verified


def preflight(need_pdfs):
    key = os.environ.get("TYPESAFE_API_KEY", "").strip()
    if not key:
        raise SystemExit("TYPESAFE_API_KEY is missing from the environment.")
    # HTTPS follows the managed proxy, which can resolve names remotely.
    if need_pdfs:
        requests.get("https://arxiv.org/", timeout=20).raise_for_status()
    response = requests.get(
        "https://api.typesafe.ai/v1/models",
        headers={"Authorization": "Bearer " + key},
        timeout=20,
    )
    response.raise_for_status()
    # GET /v1/models lists aliases. A versioned ID can be accepted without
    # appearing there. Keep the request pinned and verify each response ID.
    print(
        f"Network checks passed. Requesting {MODEL} and verifying returned IDs.",
        flush=True,
    )


def analyze(work, scores):
    df, verified = validate(work)
    table = pd.read_csv(scores)
    if len(verified) != len(df) or not table.model.eq(MODEL).all():
        raise ValueError("Missing texts or incorrect model")
    for row in table.itertuples():
        meta = verified[row.paper_id]
        if any(
            getattr(row, k) != meta[k] for k in ("text_sha256", "pdf_sha256", "pages")
        ):
            raise ValueError(f"Source mismatch for {row.paper_id}")
    draw = work / "draw.csv"
    summary = current_summary(draw, scores)
    summary["excluding_pilot"] = current_summary(draw, scores, exclude_pilot=True)
    summary["papers"] = len(df)
    summary["pages"] = int(table.pages.sum())
    summary["pages_under_40_chars"] = int(table.pages_under_40_chars.sum())
    summary["scores_sha256"] = digest(scores.read_bytes())
    influence(draw, scores).to_csv(work / "influence.csv", index=False)
    tmp = work / "summary.tmp"
    tmp.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    tmp.replace(work / "summary.json")
    report = work / "report.md"
    report.write_text(render(summary))
    print("Saved", report, flush=True)
    print(
        json.dumps(
            {
                k: v[DOMAIN]
                for k, v in [
                    ("primary", summary),
                    ("excluding_pilot", summary["excluding_pilot"]),
                ]
            },
            indent=2,
        ),
        flush=True,
    )
    print("Saved", work / "summary.json", flush=True)


def run(work, execute):
    df, verified = validate(work)
    scores = work / "alignment_word_v2_scores.csv"
    if not scores.exists():
        preflight(len(verified) < len(df))
        if not execute:
            return
        cache = work / "jev"
        cache.mkdir(exist_ok=True)
        # Validate one actual study response before starting concurrent requests.
        if verified and not any(cache.glob("*.json")):
            row = next(r for r in df.itertuples() if r.paper_id in verified)
            score(row, work / "texts", cache)
            print("First full-paper response verified and cached.", flush=True)
        try:
            collect(work, draw=work / "draw.csv")
        except SystemExit as exc:
            if "successful calls are cached" in str(exc) and any(cache.glob("*.json")):
                from alignment_word_checks import run as check_cache
                from alignment_word_release import release, OUT
                from alignment_word_embed import embed

                check_cache(work)
                scored = work / "checks/verified_scores.csv"
                OUT.mkdir(parents=True, exist_ok=True)
                embed(work, scored, OUT / "scored_passages.npz")
                release(scored, OUT)
            raise
    if execute:
        analyze(work, scores)
        from alignment_word_embed import embed
        from alignment_word_release import release, OUT

        embed(work, work / "draw.csv", work / "alignment_word_chunks.npz")
        release(scores, OUT)
        copyfile(work / "alignment_word_chunks.npz", OUT / "scored_passages.npz")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run", action="store_true", help="Use TypeSafe credits for missing scores"
    )
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    with (WORK / "collector.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another confirmatory run is active.")
        for name in ("design.json", "draw.csv"):
            if not (WORK / name).exists():
                copyfile(FROZEN / name, WORK / name)
            if (WORK / name).read_bytes() != (FROZEN / name).read_bytes():
                raise SystemExit(f"Local {name} differs from the frozen study.")
        run(WORK, args.run)
