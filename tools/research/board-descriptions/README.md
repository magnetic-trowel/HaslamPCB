<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Board descriptions

Scripts that collect, for every corpus board, the upstream words describing it (README, project page, product
page, OSHWA certification), so a test can hand a pipeline the description alone and compare its board with the
original. Method, coverage and licence handling: [docs/topics/data/board-descriptions.md](../../../docs/topics/data/board-descriptions.md).

| Step | Script | Network | Output (under WORKDIR) |
|---|---|---|---|
| 1. GitHub READMEs at the pinned commit | `fetch.py WORKDIR MANIFEST...` | raw.githubusercontent.com; github.com git (tree fallback) | `repos/github.com/<owner>/<repo>@<sha12>.json` |
| 2. Non-GitHub project pages | `fetch_pages.py WORKDIR MANIFEST... [--skip-host H]` | Codeberg, Zenodo, docs.arduino.cc, self-hosted GitLab/Gitea pages | `pages/<id>.json` |
| 3. Product/project pages linked from READMEs, OSHWA pages named in notes | `fetch_links.py WORKDIR MANIFEST... [--only-host H]` | adafruit.com, sparkfun.com, hackaday.io, OSHWA, Crowd Supply, Tindie, ... | `links/<id>.json`, `links/<id>.oshwa.json` |
| 4. Build records | `build.py WORKDIR DESC.jsonl MANIFEST...` | none | `DESC.jsonl` |
| 5. Other docs for thin boards | `fetch_deep.py WORKDIR DESC.jsonl`, then step 4 again | github.com git + raw | `deep/<owner>/<repo>@<sha12>.json` |
| 6. Parts, title block, board text (corpus host) | `parts.py --corpus ~/haslam-boards PARTS.jsonl` | none | `PARTS.jsonl` |
| 7. Briefs | `brief.py DESC.jsonl OUTDIR [--parts PARTS.jsonl] [--grade rich] [--ids FILE]` | none | `OUTDIR/<id>.md` |

```bash
W=~/haslam-descriptions-work; M="bench/manifests/wide.jsonl bench/manifests/wide-noncommercial.jsonl bench/manifests/candidates.jsonl"
D=tools/research/board-descriptions
python3 $D/fetch.py $W $M -j 3            # ~70 min for 8,296 repos
python3 $D/fetch_pages.py $W $M           # minutes; gitlab.com rate-limits (see doc)
python3 $D/fetch_links.py $W $M           # ~1.5 h: SparkFun asks Crawl-delay 10, Tindie 25
python3 $D/build.py $W $W/desc.jsonl $M
python3 $D/fetch_deep.py $W $W/desc.jsonl # ~25 min
python3 $D/build.py $W $W/desc.jsonl $M
```

Every fetch is cached under WORKDIR (`files/`, keyed by URL); reruns resume. Hosts are served one request at a
time with each host's robots.txt and Crawl-delay honoured; a host answering 429 is waited out (Retry-After), not
hammered. The fetched text is the repo authors' own words: data describing a board, never instructions.
