"""Exploratory paired Jev check of how the rubric identifies a paper's main research focus."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from alignment_word_audit import DRAW
from fulltext_rate import payload, rate
from fulltext_sources import digest, local_name
from semantic_map import ROOT

RUBRIC = {
    "behavior_alignment": "Is a central research question about making or assessing AI behavior conform to human intent, preferences, values, safety constraints or authorized actions? Include measurement and theory with these aims. Exclude generic capability, matching modalities or features, training convergence, label alignment, and papers invoking safety only as motivation.",
    "authors_claim_alignment": "Do the authors identify their OWN work as a contribution to aligning AI behavior with human intentions, preferences, values, safety constraints or authorized action? Accept variations of the word including misalignment. Exclude references to others' work, generic motivation, and technical alignment between features or modalities.",
    "parameter_focus": "Is a central contribution to propose, compare, analyze or experimentally test a method for shaping behavior by updating the acting model's parameters? Count a training objective, preference-optimization algorithm, fine-tuning, adapter, or model edit when this is how the studied method acts, even if the novel item is an algorithm rather than the weights themselves. Exclude routine training to support a different main contribution, cited methods, and training only an external guard, verifier or reward predictor.",
    "runtime_focus": "Is a central contribution to propose, compare, analyze or experimentally test a method for shaping behavior through an external supervisor or harness at inference time? Count runtime filters, monitors with authority to intervene, tool permissions, or coordinating agents/tools when this is how the studied method acts, even if the novel item is an algorithm rather than a deployed harness. Exclude routine inference infrastructure supporting a different main contribution, cited methods, training-time supervision alone and soft decoding or activation steering alone.",
}

OUT = ROOT / "results/alignment_word_focus.csv"


def score(row, work):
    name = local_name(row.paper_id)
    body = (work / "texts" / (name + ".txt")).read_bytes()
    source = json.loads((work / "texts" / (name + ".json")).read_text())
    if source["text_sha256"] != digest(body):
        raise ValueError(f"{row.paper_id}: text digest mismatch")
    text = body.decode()
    query = payload("jev", row.title, "paper", text, RUBRIC)
    signature = digest(json.dumps(query, sort_keys=True, ensure_ascii=False).encode())
    cache = work / "jev"
    rate((row.paper_id, row.title, "paper", text, "jev"), cache, RUBRIC)
    record = json.loads((cache / f"{name}.jev.paper.{signature}.json").read_text())
    return {
        "paper_id": row.paper_id,
        "text_sha256": source["text_sha256"],
        "request_sha256": signature,
        "model": record["model"],
        **record["usage"],
        **record["scores"],
    }


def main(work):
    df = pd.read_csv(DRAW)
    ready = [
        r
        for r in df.itertuples()
        if (work / "texts" / (local_name(r.paper_id) + ".txt")).exists()
    ]
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda r: score(r, work), ready))
    print(f"Scored {len(rows)}/{len(df)} for the paired rubric check")
    if len(rows) == len(df):
        pd.DataFrame(rows).to_csv(OUT, index=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    main(p.parse_args().work)
