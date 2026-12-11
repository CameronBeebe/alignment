"""One fixed layout correction after a context rejection. Preserve the raw extraction and first read."""

import json, re, shutil
from expansion_plan import WORK, digest
from alignment_word_judge import save
from fulltext_sources import local_name

PAPER = "arxiv:2412.00577"
BEFORE = "eaee440955f700071356851a45ec4014d446f153483a14a24a44ca6455098c1f"


def collapse(raw):
    cleaned = re.sub(rb" {64,}", b" ", raw)
    if (
        raw.count(b"[Page ") != cleaned.count(b"[Page ")
        or raw.split() != cleaned.split()
    ):
        raise ValueError("Change outside layout padding")
    return cleaned


def repair(work=WORK):
    slug = local_name(PAPER)
    text = work / "texts" / (slug + ".txt")
    meta = text.with_suffix(".json")
    backup = work / "before-layout-repair"
    backup.mkdir(exist_ok=True)
    for p in (text, meta):
        dest = backup / p.name
        if not dest.exists():
            shutil.copyfile(p, dest)
    raw = (backup / text.name).read_bytes()
    record = json.loads((backup / meta.name).read_text())
    if (
        digest(raw) != BEFORE
        or record["text_sha256"] != BEFORE
        or record["paper_id"] != PAPER
    ):
        raise ValueError("Unexpected edition, check the hashes")
    cleaned = collapse(raw)
    if digest(text.read_bytes()) not in {BEFORE, digest(cleaned)}:
        raise ValueError("Unknown text")
    for k in ["jev", "qwen"]:
        p = work / k / meta.name
        if not p.exists():
            continue
        content = json.loads(p.read_text())["content_sha256"]
        if content == BEFORE:
            old = backup / (k + ".json")
            if old.exists():
                raise ValueError("Earlier rating already preserved")
            p.rename(old)
        elif content != digest(cleaned):
            raise ValueError("Unknown cached judgment")
    record.update(
        raw_text_sha256=BEFORE,
        raw_characters=record["characters"],
        normalization="ASCII space runs >=64 reduced to one",
        characters=len(cleaned.decode()),
        text_sha256=digest(cleaned),
    )
    tmp = text.with_suffix(".part")
    tmp.write_bytes(cleaned)
    tmp.replace(text)
    save(meta, record)
    print(
        PAPER,
        record["pages"],
        "pages",
        len(raw),
        "to",
        len(cleaned),
        "bytes",
        digest(cleaned),
    )


if __name__ == "__main__":
    repair()
