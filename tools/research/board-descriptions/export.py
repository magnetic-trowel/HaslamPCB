# SPDX-License-Identifier: GPL-3.0-or-later
"""Split build.py records into what may be committed.

- `index.jsonl`: every board, no upstream text: grade, word count, title, sources, licence.
- `permissive.jsonl.gz`: full records (upstream text) for licence tier `permissive` only (MIT, Apache, BSD,
  CC0, CC-BY, CERN-OHL-P), each carrying its source URLs, commit and licence for attribution. Other tiers'
  text is rebuilt locally with the scripts (docs/topics/data/board-descriptions.md#licence-handling).

Usage: python export.py DESC.jsonl OUTDIR
"""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

INDEX_KEYS = ("id", "repo", "commit", "pcb_path", "license", "license_tier", "grade", "words", "board_specific",
              "title", "category", "sources")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("desc")
    ap.add_argument("out")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    n = m = 0
    with open(out / "index.jsonl", "w") as fi, gzip.open(out / "permissive.jsonl.gz", "wt", compresslevel=9) as fp:
        for line in open(a.desc):
            r = json.loads(line)
            row = {k: r.get(k) for k in INDEX_KEYS}
            row["has"] = [k for k in ("summary", "board_text", "repo_text", "other_docs_text", "product_page", "oshwa")
                          if r.get(k)]
            fi.write(json.dumps(row, ensure_ascii=False) + "\n")
            n += 1
            if r["license_tier"] == "permissive" and r["grade"] != "none":
                fp.write(json.dumps(r, ensure_ascii=False) + "\n")
                m += 1
    print(n, "indexed;", m, "permissive records with text")


if __name__ == "__main__":
    main()
