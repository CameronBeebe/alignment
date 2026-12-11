"""Fetch the draw, verify every PDF text and collect one full-paper Jev judgment per ID."""

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from alignment_word_audit import DRAW
from alignment_word_focus import RUBRIC
from fulltext_questions import QUESTIONS
from fulltext_rate import payload, rate
from fulltext_sources import digest, local_name, retrieve
from master_records import ROOT

SCORES = ROOT / "results/alignment_word_scores.csv"


# Each replacement uses the exact wording tested on the pilot.
REPLACEMENTS = {
    "alignment_relevance": "behavior_alignment",
    "alignment_framing": "authors_claim_alignment",
    "weights_primary": "parameter_focus",
    "external_primary": "runtime_focus",
}
LEVELS = [
    "The paper does not address this family of methods.",
    "The authors mention the methods as background, related work or motivation only.",
    "The authors use the methods to support a study whose research question is about something else.",
    "The authors directly investigate the methods in a secondary analysis or experiment.",
    "Investigating, proposing or comparing the methods is a main research question or contribution.",
]
METHODS = {
    "parameter_centrality": "methods for shaping AI behavior by updating the acting model's parameters, including preference training, fine-tuning, adapters and model edits. Exclude training only an external guard or verifier.",
    "runtime_centrality": "methods for shaping AI behavior through an external supervisor or harness during inference, including runtime gates, tool permissions and coordinating agents or tools. Exclude training-time supervision alone and soft decoding or activation steering alone.",
}
CURRENT = {
    **{k: v for k, v in QUESTIONS.items() if k not in REPLACEMENTS},
    **RUBRIC,
    **{
        k: {
            "type": "score",
            "instructions": f"Rate the role in the authors' own work of {method}",
            "criteria": LEVELS,
        }
        for k, method in METHODS.items()
    },
}


def score(row, sources, cache, expected=None, questions=CURRENT, *, offline=False):
    name = local_name(row.paper_id)
    meta = json.loads((sources / (name + ".json")).read_text())
    if meta.get("error"):
        raise ValueError(meta["error"])
    if meta["paper_id"] != row.paper_id:
        raise ValueError(f"{row.paper_id}: incorrect source ID")
    text = (sources / (name + ".txt")).read_bytes()
    if digest(text) != meta.get("text_sha256"):
        raise ValueError(f"{row.paper_id}: text digest mismatch")
    if expected and (meta["pdf_sha256"], meta["text_sha256"]) != expected:
        raise ValueError(f"{row.paper_id}: PDF or text differs from the frozen edition")
    content = text.decode()
    identifier = row.paper_id.removeprefix("arxiv:")
    version = re.search(
        r"arxiv\s*:\s*" + re.escape(identifier) + r"(v\d+)\b", content, re.I
    )
    version_url = (
        f"https://arxiv.org/pdf/{identifier}{version[1].lower()}" if version else ""
    )
    query = payload("jev", row.title, "paper", content, questions)
    request_hash = digest(
        json.dumps(query, sort_keys=True, ensure_ascii=False).encode()
    )
    if not offline:
        rate((row.paper_id, row.title, "paper", content, "jev"), cache, questions)
    result = json.loads((cache / f"{name}.jev.paper.{request_hash}.json").read_text())
    if (
        result["paper_id"] != row.paper_id
        or result["model"] != query["model"]
        or result["request_sha256"] != request_hash
        or result["content_sha256"] != meta["text_sha256"]
        or not query["questions"].keys() <= result["scores"].keys()
    ):
        raise ValueError(f"{row.paper_id}: mismatched or incomplete Jev record")
    return {
        "paper_id": row.paper_id,
        "versioned_pdf_url": version_url,
        **{
            k: meta[k]
            for k in (
                "pdf_sha256",
                "text_sha256",
                "url",
                "pages",
                "pages_under_40_chars",
            )
        },
        **{k: result[k] for k in ("request_sha256", "model", "long_context")},
        **(result["usage"] or {}),
        **result["scores"],
    }


def collect(work, draw=DRAW, pilot=False, workers=4):
    df = pd.read_csv(draw)
    if df.empty or df.paper_id.duplicated().any():
        raise ValueError("Draw must contain unique papers")
    if pilot and draw.resolve() != DRAW.resolve():
        raise ValueError("Pilot reproduction requires the frozen pilot draw")
    questions = None if pilot else CURRENT
    output = SCORES if pilot else work / "alignment_word_v2_scores.csv"
    sources, cache = work / "texts", work / "jev"
    cache.mkdir(parents=True, exist_ok=True)
    frozen = {}
    if SCORES.exists():
        frozen = {
            r.paper_id: (r.pdf_sha256, r.text_sha256)
            for r in pd.read_csv(SCORES).itertuples()
        }
    jobs, rows, failures = [], [], []

    def finish(pid, job):
        try:
            rows.append(job.result())
        except Exception as exc:
            failures.append((pid, str(exc)[:240]))
            print(*failures[-1], flush=True)
            if str(exc).startswith(("HTTP 401", "HTTP 402", "HTTP 403")):
                raise SystemExit("TypeSafe access failed. Completed scores are cached.")
        if (len(rows) + len(failures)) % 10 == 0:
            print(
                f"{len(rows)}/{len(df)} scores verified, {len(failures)} failures",
                flush=True,
            )

    with ThreadPoolExecutor(workers) as pool:
        for i, row in enumerate(df.itertuples()):
            if len(jobs) >= workers:
                finish(*jobs.pop(0))
            retrieve(sources, rows=df.iloc[i : i + 1])
            jobs.append(
                (
                    row.paper_id,
                    pool.submit(
                        score, row, sources, cache, frozen.get(row.paper_id), questions
                    ),
                )
            )
    for pid, job in jobs:
        finish(pid, job)
    if failures:
        raise SystemExit(f"{len(rows)}/{len(df)} complete; successful calls are cached")
    tmp = output.with_suffix(".tmp")
    pd.DataFrame(rows).to_csv(tmp, index=False)
    tmp.replace(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("--draw", type=Path, default=DRAW)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--reproduce-pilot", action="store_true")
    args = p.parse_args()
    collect(args.work, args.draw, args.reproduce_pilot, args.workers)
