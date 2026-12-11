"""Generate a blind review packet and an optional SciPhi /label/ batch. No uploads."""

import argparse, json, re
from pathlib import Path
from alignment_word_compare import load, labels, OUT, RUBRIC, pd
from fulltext_sources import digest

BATCH = "alignment-v1"
TITLES = [
    "Behavior alignment",
    "Author framing",
    "Parameter updates",
    "Runtime supervision",
]
TEMPLATE = Path(__file__).with_name("alignment_review.html")


def rank(pid):
    return digest(("blinded-review-v1:" + pid).encode())


def packet(j, q):
    # Compare domain contributions. Disagreements outside both domains are immaterial.
    a, b = labels(j), labels(q)
    eligible = ((a > 0) | (b > 0)) & j.versioned_pdf_url.notna()
    ids = []
    for same in (False, True):
        group = j.loc[eligible & ((a == b) == same)]
        selected = sorted(
            group.paper_id,
            key=lambda pid: (
                (
                    (
                        group.loc[group.paper_id.eq(pid), "stratum"].iloc[0]
                        != "other_variant"
                    )
                    if not same
                    else False
                ),
                rank(pid),
            ),
        )[:6]
        ids.extend(selected)
    if len(ids) != 12:
        raise ValueError("Check number of review cases")
    return make_packet(
        j, sorted(ids, key=lambda x: rank("order:" + x)), BATCH, require_version=True
    )


def make_packet(j, ids, batch, require_version):
    items = []
    index = []
    for pid in ids:
        row = j.loc[j.paper_id.eq(pid)].iloc[0]
        if not isinstance(row.versioned_pdf_url, str) or not re.fullmatch(
            r"https://arxiv.org/pdf/[0-9.]+(?:v[0-9]+)"
            + ("" if require_version else "?"),
            row.versioned_pdf_url,
        ):
            raise ValueError("Missing versioned PDF " + pid)
        for i, (k, question) in enumerate(RUBRIC.items()):
            uid = digest((batch + row.text_sha256 + k + question).encode())[:10]
            items.append(
                dict(
                    id=uid,
                    page="alignment",
                    claim=dict(id=f"A{i+1}", short=TITLES[i], text=row.title),
                    layer="paragraph",
                    ctx=row.abstract,
                    hs=0,
                    he=len(row.abstract.encode("utf-16-le")) // 2,
                    truncated=False,
                    source=f"Open full paper · {pid} ↗",
                    url=row.versioned_pdf_url,
                    q="Check the linked paper before answering. " + question,
                )
            )
            index.append(
                dict(id=uid, paper_id=pid, text_sha256=row.text_sha256, question=k)
            )
    if len(set(i["id"] for i in items)) != len(items):
        raise ValueError("Duplicate ID")
    return dict(schema="label-batch@1", batch=batch, n=len(items), items=items), index


def build(j, q, out):
    batch, index = packet(j, q)
    save_packet(batch, index, out)


def save_packet(batch, index, out):
    payload = json.dumps(batch, ensure_ascii=False, indent=2)
    (out / (batch["batch"] + ".json")).write_text(payload + "\n")
    pd.DataFrame(index).to_csv(out / "review-key.csv", index=False)
    (out / "review.html").write_text(
        TEMPLATE.read_text().replace("/*DATA*/", payload.replace("<", r"\u003c"))
    )


def stage(out, site, batch_name=BATCH):
    # Read the site's existing analytics tags locally, never include them in offline copies.
    home = (site / "index.html").read_text()
    tags = [
        line.strip()
        for line in home.splitlines()
        if 'src="/track.js"' in line
        or "static.cloudflareinsights.com/beacon.min.js" in line
    ]
    if len(tags) != 2 or not (site / "label/label.js").exists():
        raise ValueError("Expected SciPhi source checkout")
    dest = site / "alignment"
    batch = site / "label" / (batch_name + ".json")
    if dest.exists() or batch.exists():
        raise ValueError("Refusing to overwrite an existing study")
    dest.mkdir()
    batch.write_bytes((out / batch.name).read_bytes())
    for name in ["judge.csv", "comparison.json", "estimates.json", "study.csv"]:
        if not (out / name).is_file():
            continue
        (dest / name).write_bytes((out / name).read_bytes())
    html = (
        (out / "report.html")
        .read_text()
        .replace('href="review.html"', f'href="/label/?batch={batch_name}"')
    )
    html = html.replace(
        "<header>",
        '<body><main data-track="alignment"><a href="/">SciPhi</a> &nbsp; / &nbsp; <a href="/harness/">Harness</a><header>',
        1,
    )
    html = html.replace("</html>", "</main>\n" + "\n".join(tags) + "\n</body></html>")
    (dest / "index.html").write_text(html)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-site", type=Path)
    args = parser.parse_args()
    build(*load(pd.read_csv(OUT / "papers.csv"), OUT / "judge.csv"), OUT)
    if args.stage_site:
        stage(OUT, args.stage_site)
