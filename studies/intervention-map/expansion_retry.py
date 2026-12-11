"""Retry failed PDFs only. Try the original arXiv edition on a missing or mismatched latest version."""

import json, time
from fulltext_sources import PDF_TITLES

# The v2 PDF title differs from the arXiv listing. All five listed authors
# match in order on the first page of the manuscript at the same ID.
ALIASES = {
    "arxiv:2607.25961": (
        "v2",
        "PRISM-AH: Knowledge-Guided Reasoning over Structured Multimodal Evidence for Ambivalence and Hesitancy Recognition",
    )
}
from expansion_plan import verify, WORK
from expansion_fetch import TEXT, download, local_name, extract_pdf
from alignment_word_judge import save


def retry():
    for row in verify():
        pid = row["paper_id"]
        meta = TEXT / (local_name(pid) + ".json")
        if not meta.exists() or meta.with_suffix(".txt").exists():
            continue
        d = json.loads(meta.read_text())
        if "error" not in d:
            continue
        version = (
            "v1"
            if any(s in d["error"] for s in ["404", "Unverified", "Insufficient"])
            else ""
        )
        if pid in ALIASES:
            version, PDF_TITLES[pid] = ALIASES[pid]
        try:
            url, resp = download(row, version)
            rec = extract_pdf(
                resp, url, pid, row["title"], meta.with_suffix(".txt"), row["abstract"]
            )
            rec["fallback_after"] = d["error"]
            save(meta, rec)
            print(pid, version, rec["pages"], flush=True)
        except Exception as e:
            print(pid, type(e).__name__, str(e)[:120], flush=True)
        time.sleep(3)


if __name__ == "__main__":
    retry()
