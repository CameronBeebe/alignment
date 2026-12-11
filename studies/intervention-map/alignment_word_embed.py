"""Embed consecutive windows covering all extracted pages in the frozen draw."""

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from transformers import AutoModel, AutoTokenizer

from alignment_word_audit import DRAW
from fulltext_sources import digest, local_name
from semantic_map import MODEL, REV, ROOT

WINDOW = 384
PILOT_OUT = ROOT / "results/alignment_word_chunks.npz"


def embed(work, draw=DRAW, output=PILOT_OUT, threads=4):
    if draw.resolve() != DRAW.resolve() and output.resolve() == PILOT_OUT.resolve():
        raise ValueError("Use a separate --output for a new draw")
    if output.suffix != ".npz":
        raise ValueError("Embedding output must have an .npz extension")
    df = pd.read_csv(draw)
    if df.empty or df.paper_id.nunique() != len(df):
        raise ValueError("Expected unique paper IDs")
    tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REV)
    encoder = AutoModel.from_pretrained(MODEL, revision=REV).eval()
    torch.set_num_threads(threads)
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
        meta = json.loads(path.with_suffix(".json").read_text())
        if meta["paper_id"] != pid or checksum != meta["text_sha256"]:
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
            with tempfile.NamedTemporaryFile(dir=cache, delete=False) as temp:
                np.savez(
                    temp, vectors=np.vstack(matrix), lengths=[len(w) for w in windows]
                )
            Path(temp.name).replace(saved)
        with np.load(saved) as arr:
            n = len(arr["vectors"])
            sizes = arr["lengths"]
            if (
                not n
                or len(sizes) != n
                or not np.all(sizes[:-1] == WINDOW)
                or not 0 < sizes[-1] <= WINDOW
            ):
                raise ValueError(f"{pid}: invalid passage coverage")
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
    temporary = output.with_suffix(".tmp.npz")
    np.savez_compressed(
        temporary,
        vectors=matrix,
        paper_id=ids,
        text_sha256=hashes,
        token_start=starts,
        token_count=lengths,
        model=MODEL,
        revision=REV,
        window=WINDOW,
    )
    temporary.replace(output)
    print(f"{len(df)} papers, {len(matrix)} windows, {sum(lengths)} tokens")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("--draw", type=Path, default=DRAW)
    p.add_argument("--output", type=Path, default=PILOT_OUT)
    args = p.parse_args()
    embed(args.work, args.draw, args.output)
