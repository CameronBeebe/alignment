"""Resumable dual scoring with pre-call USD reservations. No paid calls without --run."""

import argparse, fcntl, json, os, threading, time
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from decimal import Decimal
import requests
from expansion_plan import WORK, verify, digest, signature, CORE, CURRENT, MODEL, audit
from fulltext_sources import local_name
from fulltext_rate import SERVICES, unpack_jev, payload
from alignment_word_confirm import preflight
from alignment_word_judge import save

CEILING = {"jev": Decimal("3.25"), "qwen": Decimal("5.40")}
RESERVE = {"jev": Decimal("0.012"), "qwen": Decimal("0.027")}
JEV_PRICE = Decimal("0.000000042")
DIR = WORK / "billing"
TEXT = WORK / "texts"
LOCK = threading.Lock()


class Ledger:
    def __init__(self, root=DIR):
        self.root = root
        self.amount = {k: Decimal(0) for k in CEILING}
        self.count = {}
        for k in CEILING:
            (root / k).mkdir(parents=True, exist_ok=True)
            for p in (root / k).glob("*.json"):
                d = json.loads(p.read_text())
                self.amount[k] += Decimal(d["cost"])
                key = (k, d["paper_id"])
                self.count[key] = max(self.count.get(key, 0), d["attempt"] + 1)

    def reserve(self, k, pid, sha):
        with LOCK:
            if self.amount[k] + RESERVE[k] > CEILING[k]:
                raise RuntimeError("Spending limit reached for " + k)
            key = (k, pid)
            i = self.count.get(key, 0)
            p = self.root / k / (local_name(pid) + f".{i}.json")
            if p.exists():
                raise ValueError("Attempt ledger conflict")
            entry = dict(
                paper_id=pid,
                attempt=i,
                request_sha256=sha,
                cost=str(RESERVE[k]),
                state="reserved",
            )
            save(p, entry)
            self.amount[k] += RESERVE[k]
            self.count[key] = i + 1
            return p

    def finish(self, k, p, cost, state):
        if not cost.is_finite() or not 0 <= cost <= RESERVE[k]:
            raise RuntimeError("Unexpected charge, stopping")
        with LOCK:
            d = json.loads(p.read_text())
            if d["state"] != "reserved":
                raise ValueError("Already accounted")
            save(p, dict(d, cost=str(cost), state=state))
            self.amount[k] += cost - RESERVE[k]


def body_for(row, k, meta):
    pid = row["paper_id"]
    if meta["paper_id"] != pid or meta["pages"] < 1 or meta.get("error"):
        raise ValueError("Invalid source")
    if k == "qwen":
        return audit.request(dict(row, text_sha256=meta["text_sha256"]))
    b = (TEXT / (local_name(pid) + ".txt")).read_bytes()
    if digest(b) != meta["text_sha256"]:
        raise ValueError("Changed source")
    return payload("jev", row["title"], "paper", b.decode(), CURRENT)


def response_path(row, k):
    return WORK / k / (local_name(row["paper_id"]) + ".json")


class Throttle(Exception):
    pass


def call(row, k, ledger):
    pid = row["paper_id"]
    path = response_path(row, k)
    meta = json.loads((TEXT / path.name).read_text())
    body = body_for(row, k, meta)
    sha = signature(body)
    if path.exists():
        d = json.loads(path.read_text())
        if (d["paper_id"], d["request_sha256"], d["content_sha256"], d["model"]) != (
            pid,
            sha,
            meta["text_sha256"],
            body["model"],
        ):
            raise ValueError("Cached request mismatch")
        return
    url, key = SERVICES[k]
    headers = {
        "Authorization": "Bearer " + os.environ[key],
        "Content-Type": "application/json",
    }
    if k == "jev":
        headers["TypeSafe-Danger-Zone-Long-Context"] = "true"
    attempt = ledger.reserve(k, pid, sha)
    result = requests.post(
        url,
        headers=headers,
        data=json.dumps(body, sort_keys=True, ensure_ascii=False).encode(),
        timeout=(15, 180),
        allow_redirects=False,
    )
    if result.status_code in (400, 401, 402, 403, 404, 413, 422, 429):
        ledger.finish(k, attempt, Decimal(0), "rejected_" + str(result.status_code))
    if result.status_code == 429:
        delay = result.headers.get("Retry-After", "")
        raise Throttle(max(30, int(delay) if delay.isdigit() else 0))
    if result.status_code != 200:
        raise ValueError("HTTP " + str(result.status_code) + " " + result.text[:95])
    reply = result.json()
    usage = reply.get("usage") or {}
    if k == "jev":
        tokens = usage.get("input_tokens")
        if type(tokens) != int or tokens <= 0:
            raise ValueError("Missing usage")
        cost = JEV_PRICE * tokens
    else:
        if usage.get("cost") is None:
            raise ValueError("Missing cost")
        cost = Decimal(str(usage["cost"]))
    ledger.finish(k, attempt, cost, "reported")
    if reply.get("model") != body["model"]:
        raise RuntimeError("Unexpected model")
    if k == "jev":
        scores = unpack_jev(body["questions"], reply["answers"])
    else:
        answer = reply["choices"][0]
        if answer.get("finish_reason") != "stop":
            raise ValueError("Incomplete second read")
        scores = audit.decode(answer["message"]["content"])
    save(
        path,
        dict(
            paper_id=pid,
            model=reply["model"],
            request_sha256=sha,
            content_sha256=meta["text_sha256"],
            provider=reply.get("provider"),
            usage=usage,
            scores=scores,
            cost=str(cost),
        ),
    )


def run(args):
    rows = verify()
    audit.WORK = WORK
    ledger = Ledger()
    core = {
        r["paper_id"]
        for h, n in CORE.items()
        for r in [x for x in rows if x["stratum"] == h][:n]
    }
    for k in CEILING:
        (WORK / k).mkdir(exist_ok=True)
    pending = {
        (r["paper_id"], k): r
        for r in rows
        for k in CEILING
        if not response_path(r, k).exists()
    }
    print(
        "Missing",
        len(pending),
        "of",
        len(rows) * 2,
        "reserved or spent",
        ledger.amount,
        flush=True,
    )
    if not args.run:
        return
    preflight(False)
    if not os.getenv("OPENROUTER_API_KEY"):
        raise ValueError("No second key")
    running = {}
    count = 0
    failures = 0
    idle = time.monotonic()
    pause = dict.fromkeys(CEILING, 0)
    caps = {"jev": 6, "qwen": 8}
    throttles = dict.fromkeys(CEILING, 0)
    with ThreadPoolExecutor(args.workers) as pool:
        while pending or running:
            if not args.limit or count + len(running) < args.limit:
                core_pending = any(pid in core and k == "qwen" for pid, k in pending)
                available = {
                    k: (
                        c - sum(x[1] == k for x in running.values())
                        if time.monotonic() >= pause[k]
                        else 0
                    )
                    for k, c in caps.items()
                }
                for key in list(pending):
                    if max(available.values()) <= 0:
                        break
                    if len(running) >= args.workers or (
                        args.limit and count + len(running) >= args.limit
                    ):
                        break
                    pid, k = key
                    if not available[k]:
                        continue
                    if k == "qwen" and core_pending and pid not in core:
                        continue
                    p = TEXT / (local_name(pid) + ".json")
                    if not p.exists() or not p.with_suffix(".txt").exists():
                        continue
                    available[k] -= 1
                    row = pending.pop(key)
                    running[pool.submit(call, row, k, ledger)] = key
            if not running:
                if (
                    args.limit and count >= args.limit
                ) or time.monotonic() - idle > args.idle:
                    break
                time.sleep(3)
                continue
            for f in wait(running, timeout=2, return_when=FIRST_COMPLETED).done:
                key = running.pop(f)
                try:
                    f.result()
                except Throttle as e:
                    k = key[1]
                    if time.monotonic() >= pause[k]:
                        throttles[k] += 1
                        caps[k] = max(2, caps[k] - 1)
                        if throttles[k] > 16:
                            raise RuntimeError("Repeated throttling")
                        pause[k] = time.monotonic() + max(
                            e.args[0], min(120, 15 * throttles[k])
                        )
                        print("Pausing", k, "new worker limit", caps[k], flush=True)
                    pending[key] = next(r for r in rows if r["paper_id"] == key[0])
                except Exception as e:
                    failures += 1
                    print("Failed", key, type(e).__name__, str(e)[:125], flush=True)
                    if (
                        isinstance(e, RuntimeError)
                        or str(e).startswith(
                            ("HTTP 401", "HTTP 402", "HTTP 403", "HTTP 429")
                        )
                        or failures >= 12
                    ):
                        raise
                idle = time.monotonic()
                count += 1
                if count % 40 == 0:
                    print(
                        count, "attempts", failures, "errors", ledger.amount, flush=True
                    )
    print(
        "Finished",
        count,
        "attempts, failures",
        failures,
        "pending",
        len(pending),
        ledger.amount,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--workers", type=int, default=10)
    p.add_argument("--idle", type=int, default=180)
    p.add_argument("--limit", type=int)
    WORK.mkdir(exist_ok=True)
    with (WORK / "scoring.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(p.parse_args())
