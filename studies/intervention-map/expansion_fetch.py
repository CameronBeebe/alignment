"""Retrieve only IDs in the probability sample. Cache verified texts, no scoring."""

import fcntl, json, time, threading, argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import requests
from expansion_plan import WORK, verify, digest, CORE
from fulltext_sources import extract_pdf, local_name

TEXT = WORK / "texts"
UA = "AlignmentAttentionStudy/1.0 (+https://github.com/CameronBeebe/alignment)"
local = threading.local()


def download(row, version):
    if not hasattr(local, "session"):
        local.session = requests.Session()
        local.session.headers["User-Agent"] = UA
    link = "https://arxiv.org/pdf/" + row["paper_id"].split(":")[1] + version
    r = local.session.get(link, timeout=(12, 75))
    r.raise_for_status()
    return link, r


def main(retry, version):
    TEXT.mkdir(parents=True, exist_ok=True)
    rows = verify()

    def needed(row):
        m = TEXT / (local_name(row["paper_id"]) + ".json")
        if not m.exists():
            return True
        d = json.loads(m.read_text())
        if "error" in d:
            return retry
        if d["paper_id"] != row["paper_id"] or d["text_sha256"] != digest(
            m.with_suffix(".txt").read_bytes()
        ):
            raise ValueError("Bad cache")
        return False

    # Fill core first, proceeding backwards while the standalone holdout collector
    # approaches from the other end. Recheck the cache at dispatch and on arrival.
    groups = [[r for r in rows if r["stratum"] == h] for h in CORE]
    todo = []
    for core in [True, False]:
        for g, n in zip(groups, CORE.values()):
            todo.extend(reversed(g[:n] if core else g[n:]))
    todo = list(reversed([r for r in todo if needed(r)]))
    running = {}
    next_burst = 0
    count = 0
    with ThreadPoolExecutor(max_workers=12) as pool:
        while todo or running:
            now = time.monotonic()
            if now >= next_burst and todo and len(running) <= 9:
                for _ in range(min(3, len(todo))):
                    row = todo.pop()
                    if needed(row):
                        running[pool.submit(download, row, version)] = row
                next_burst = time.monotonic() + 1.65
            if not running:
                time.sleep(0.25)
                continue
            for f in wait(running, timeout=0.45, return_when=FIRST_COMPLETED).done:
                row = running.pop(f)
                if not needed(row):
                    continue
                pid = row["paper_id"]
                meta = TEXT / (local_name(pid) + ".json")
                try:
                    url, resp = f.result()
                    rec = extract_pdf(
                        resp,
                        url,
                        pid,
                        row["title"],
                        meta.with_suffix(".txt"),
                        row["abstract"],
                    )
                    count += 1
                except Exception as e:
                    code = getattr(getattr(e, "response", None), "status_code", 0)
                    if code in (403, 429, 503):
                        next_burst = max(
                            next_burst,
                            time.monotonic()
                            + max(
                                60,
                                int(e.response.headers.get("Retry-After", "60") or 60),
                            ),
                        )
                    rec = dict(paper_id=pid, error=str(e)[:190])
                    print(pid, rec["error"], flush=True)
                tmp = meta.with_suffix(".tmp")
                tmp.write_text(json.dumps(rec) + "\n")
                tmp.replace(meta)
                if count % 25 == 0:
                    print(
                        "Verified",
                        count,
                        "pending",
                        len(todo) + len(running),
                        flush=True,
                    )


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--retry", action="store_true")
    args.add_argument("--v1", action="store_true")
    a = args.parse_args()
    with (WORK / "fetch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        main(a.retry, "v1" if a.v1 else "")
