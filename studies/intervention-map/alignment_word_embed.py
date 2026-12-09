"""Embed consecutive windows covering all extracted pages in the frozen draw."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from transformers import AutoModel, AutoTokenizer

from alignment_word_audit import DRAW
from fulltext_sources import digest, local_name
from semantic_map import MODEL, REV, ROOT

WINDOW = 384


def embed(work):
    df = pd.read_csv(DRAW)
    tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REV)
    encoder = AutoModel.from_pretrained(MODEL, revision=REV).eval()
    torch.set_num_threads(4)
    prefix = tokenizer.encode("passage: ", add_special_tokens=False)
    sources = work / "texts"
    cache = work / "vectors"
    cache.mkdir(parents=True, exist_ok=True)
    ids, hashes, starts, lengths, vectors = [], [], [], [], []
    for pid in df.paper_id:
        path = sources / (local_name(pid) + ".txt")
        if not path.exists():
            continue
        raw = path.read_bytes()
        checksum = digest(raw)
        if checksum != json.loads(path.with_suffix(".json").read_text())["text_sha256"]:
            raise ValueError(f"{pid}: text fingerprint mismatch")
        saved = cache / f"{REV}-{WINDOW}-{checksum}.npz"
        if not saved.exists():
            tokens = tokenizer.encode(
                raw.decode(), add_special_tokens=False, verbose=False
            )
            windows = [tokens[i : i + WINDOW] for i in range(0, len(tokens), WINDOW)]
            matrix = []
            with torch.inference_mode():
                for offset in range(0, len(windows), 16):
                    rows = [
                        tokenizer.build_inputs_with_special_tokens(prefix + w)
                        for w in windows[offset : offset + 16]
                    ]
                    batch = tokenizer.pad(
                        {"input_ids": rows}, padding=True, return_tensors="pt"
                    )
                    hidden = encoder(**batch).last_hidden_state
                    mask = batch.attention_mask.unsqueeze(-1)
                    pooled = (hidden * mask).sum(1) / mask.sum(1)
                    matrix.append(torch.nn.functional.normalize(pooled, dim=1).numpy())
            np.savez(
                saved, vectors=np.vstack(matrix), lengths=[len(w) for w in windows]
            )
        with np.load(saved) as arr:
            n = len(arr["vectors"])
            ids.extend([pid] * n)
            hashes.extend([checksum] * n)
            starts.extend(range(0, n * WINDOW, WINDOW))
            lengths.extend(arr["lengths"])
            vectors.append(arr["vectors"])
    if len(set(ids)) != len(df):
        print(f"Cached embeddings for {len(set(ids))}/{len(df)} papers")
        return
    matrix = np.vstack(vectors)
    if not np.allclose(np.linalg.norm(matrix, axis=1), 1, atol=1e-4):
        raise ValueError("Invalid embedding norms")
    np.savez_compressed(
        ROOT / "results/alignment_word_chunks.npz",
        vectors=matrix,
        paper_id=ids,
        text_sha256=hashes,
        token_start=starts,
        token_count=lengths,
        model=MODEL,
        revision=REV,
        window=WINDOW,
    )
    print(f"{len(df)} papers, {len(matrix)} windows, {sum(lengths)} tokens")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    embed(p.parse_args().work)
