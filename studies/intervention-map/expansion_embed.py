"""Generate two self-contained passage archives without mixing draws."""

import argparse, time
import pandas as pd
from expansion_plan import WORK, OUT, verify, POPS, DATA
from alignment_word_embed import embed
from fulltext_sources import local_name


def main(follow):
    df = pd.DataFrame(verify())
    OUT.mkdir(exist_ok=True, parents=True)
    ready = -1
    deadline = time.monotonic() + 300
    while True:
        n = sum(
            (WORK / "texts" / (local_name(pid) + ".txt")).exists()
            for pid in df.paper_id
        )
        if (
            n == len(df)
            or n - ready >= 120
            or not follow
            or time.monotonic() > deadline
        ):
            for h in POPS:
                draw = WORK / (h + ".csv")
                df.loc[df.stratum == h].to_csv(draw, index=False)
                dest = OUT / (h + "_passages.npz")
                embed(WORK, draw, dest)
            if n == len(df) or not follow or time.monotonic() > deadline and n == ready:
                return
            ready = n
            deadline = time.monotonic() + 300
        time.sleep(20)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--follow", action="store_true")
    main(p.parse_args().follow)
