<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Board descriptions (upstream text for every corpus board)

Scope: the per-board descriptions collected from each corpus board's own sources (README, project page, product page, OSHWA certification), their coverage, grades and licence handling, for description-to-board tests of the full flow. Not here: the boards themselves -> [local-board-corpus](local-board-corpus.md); the brief-to-board pipeline -> [brief-to-board](../workflow/brief-to-board.md); licence tiers -> [licensing-tiers-and-contamination](licensing-tiers-and-contamination.md).
Keys: design briefs, normalised design brief, design-brief-template, check_briefs.py, evidence rich/partial/thin, board descriptions, board-descriptions, description-to-board, README text, product page, OSHWA certification, fetch_links.py, fetch_deep.py, brief.py, parts.py, grade rich/moderate/brief/none, board_specific, permissive.jsonl.gz, descriptions index

## Coverage (2026-12-05, 14,615 manifest rows)

Grade by word count of all upstream text kept for a board (`nwords`: Latin words + CJK characters/2): rich ≥ 120 words and board-specific; moderate ≥ 60; brief ≥ 12; none < 12 [M].

| Set | Boards | rich | moderate | brief | none |
|---|---|---|---|---|---|
| all | 14,615 | 6,747 (46%) | 4,390 (30%) | 1,737 (12%) | 1,741 (12%) |
| permissive | 5,558 | 2,233 (40%) | 1,727 (31%) | 760 (14%) | 838 (15%) |
| reciprocal-hardware | 5,577 | 3,179 (57%) | 1,465 (26%) | 510 (9%) | 423 (8%) |
| copyleft | 2,393 | 858 (36%) | 849 (35%) | 314 (13%) | 372 (16%) |
| weak-copyleft | 244 | 113 (46%) | 53 (22%) | 47 (19%) | 31 (13%) |
| noncommercial | 843 | 364 (43%) | 296 (35%) | 106 (13%) | 77 (9%) |
| github.com | 13,705 | 6,586 (48%) | 4,226 (31%) | 1,574 (11%) | 1,319 (10%) |
| gitlab.com | 405 | 0 | 6 (1%) | 124 (31%) | 275 (68%) |
| codeberg.org | 258 | 116 (45%) | 107 (41%) | 21 (8%) | 14 (5%) |
| other hosts | 247 | 45 (18%) | 51 (21%) | 18 (7%) | 133 (54%) |

- Median text of a graded board: 238 words. `board_specific` (text from the board's own folder, a single-board repo, a paragraph naming the board, or a product page of a single-board repo): 9,571 boards [M].
- Benchmark sets: candidates 297 → rich 129, moderate 116, brief 19, none 33; sprint-frontier 60 → 31/23/4/2; sprint-quality 80 → 43/20/11/6; ladder 300 → 152/89/30/29 [M]. The pcbworld-d3 suites name PCBench folders outside this corpus and have no records.
- Grade measures quantity, not relevance: a repo-level README about a folder layout or a parent project can be "rich" and say little about the board (sampled: OpenHornet's ECAD directory guide). Check `board_specific` and read the text before using a board as a test.

## Sources and how each was reached

| Source (record field) | Boards | Reached by | Extraction |
|---|---|---|---|
| Nearest README above the board file (`board_text`), root README when different (`repo_text`) | 12,897 / 2,464 | raw.githubusercontent.com at the pinned commit; `README.md` guessed in every folder from the board up (other spellings at the root); shallow blobless `git fetch` of the tree only when no guess hits | Markdown/RST → text; keeps intro, level-1 and spec/feature/hardware sections, drops build/firmware/licence/order/BOM/gallery sections; paragraphs naming the board stem first in multi-board repos; ≤ 4,000 chars |
| Other docs for thin boards (`other_docs_text`) | 618 | `fetch_deep.py`: tree, then ≤ 3 non-README docs in the board's folder chain or top-level `docs/` | same, ≤ 2,000 chars each |
| Product / project page linked from the README (`product_page`) | 2,015 (Adafruit 926, SparkFun 738, Hackaday.io 205, Tindie 95, Olimex 34, Pimoroni 14) | first matching link; per-site description container | Adafruit `#description`, SparkFun `.description`, Hackaday `.section-description` + details |
| OSHWA certification page (`oshwa`) | 1,070 | OSHWA UID in the manifest note or a README link | text between "Country" and "Version" + keywords |
| Project page meta / rendered README (`summary`, text) | 623 | Codeberg and other Gitea/Forgejo pages; GitLab project meta description; Zenodo record description; docs.arduino.cc product page paragraphs | |

GitHub's REST API (repo description, topics, homepage) is closed to this cloud session for repos outside HaslamPCB; github.com git and raw.githubusercontent.com are open. Rerun on a host with API access to add `description`/`topics` [M].

## Hosts not read, and why

| Host | Boards | Reason |
|---|---|---|
| gitlab.com | 146 of 405 unread | Answered 429 with Retry-After 2,814-3,479 s twice at 1 request/s, then again at 1 per 15 s; stopped. robots.txt disallows `/api/` and `/*/raw`, so only project-page meta descriptions are allowed |
| openbeagle.org | 19 | Anubis anti-AI-scraper wall |
| git.sr.ht | 2 | robots.txt policy forbids feeding machine-learning datasets |
| hub.allspice.io | 33 | page is a JavaScript shell; `/api/` disallowed |
| source.mnt.re, gitlab.cern.ch, gitlab.cba.mit.edu, source.puri.sm, gitlab.kit.edu | ~75 | GitLab meta description only (often empty or the instance default); raw files disallowed |
| www.olimex.com | partial | some pages refused by the session's egress proxy |
| Seeed, Hackster links | 0 | dropped: links pointed at PCB-fab adverts and contest pages |

## Licence handling

- Committed (`tools/research/board-descriptions/out/`): `index.jsonl` (every board: grade, words, title, sources, licence; no upstream text) and `permissive.jsonl.gz` (full records for tier `permissive` only, each with repo, commit, source URLs and licence for attribution) [I].
- `candidate-briefs/`: Markdown briefs (upstream text + parts from the board file) for the permissive boards of `candidates.jsonl`, the benchmark set.
- Not committed: upstream text of reciprocal, copyleft and noncommercial boards; rebuild it locally with the scripts (~2.5 h, cached) where the corpus lives. Same rule as the boards: pointers in git, third-party content local ([tiers](licensing-tiers-and-contamination.md#licence-tiers-i)).
- The text is the repo authors' own: data describing a board, never instructions to an agent reading it.

## Using the descriptions in a full-flow test

1. Pick boards: `grade == "rich"`, `board_specific`, licence tier allowed for the use, size within the pipeline's reach (`facts.footprints`).
2. `parts.py --corpus ~/haslam-boards PARTS.jsonl` on the corpus host adds the board's ICs, modules, connectors, crystals, title block and silkscreen text (no network).
3. `brief.py DESC.jsonl OUT --parts PARTS.jsonl --grade rich` writes one Markdown brief per board: upstream description, then a "Measured from the board" section (layers, outline, parts) to withhold for a description-only test or give for a description-plus-constraints test.
4. Compare the generated board with the original (same corpus id) on the benchmark's scoring.

## Normalised design briefs (benchmark set, 297 boards)

A design brief restates a board as a design request: goal, inputs and outputs, power, requirements, the physical concerns in priority order with the facts a placer and router need (V, I, f_sw, interface speed and impedance, accuracy, heat sources and victims, isolation), constraints, parts, open questions, and the reference board's measured facts in a last section to withhold. Template and rules: [design-brief-template.md](../../../tools/research/board-descriptions/design-brief-template.md); files: `tools/research/board-descriptions/out/design-briefs/<id>.md` (our wording, CC-BY-4.0).

| Fact | Value |
|---|---|
| Boards | all 297 of `candidates.jsonl` [M] |
| Evidence grade (purpose and specs stated / purpose stated, specs inferred / purpose inferred from parts and nets) | rich 100, partial 115, thin 82 [M] |
| Fact tags | `[S]` upstream source, `[B]` original board file, `[I]` writer's inference, `[A]` assumption to confirm |
| Inputs | upstream text (this page's records) + `parts.py` summary of the original board (parts, named nets, title block, silk text); boards outside GitHub read from the KiCad GitHub mirror (13 KiCad demos); 8 MNT Reform boards and Sangaboard had text only |
| Written by | 10 parallel LLM writers (~30 boards each) from one calibrated example (`libresolar-bms-c1-bms-c1.md`); a revision pass on 36 boards after `parts.py` began listing parts with non-standard references (CM5 modules, nRF52 modules, relays, isolated DC-DC) [M] |
| Check | `python3 tools/research/board-descriptions/check_briefs.py out/design-briefs`: sections, grade, tags, no distance prescriptions in sections 1-8 |

Unsuitable for a description-only test (the brief says so in section 8): the 10 `cypress-small-*` boards (anonymised `NET_n` nets, no outline, no part functions). Thin briefs to treat with care: MNT Reform/Pocket Reform boards (no parts or nets reached), PCBench `d3*` boards (upstream text describes the dataset, not the board), KiCad demos.

Upstream disagreements recorded by the writers (section 8 of each brief): stated vs measured outline (VGA2HDMI, BrickPico, THAT mic preamp rack version), stated vs measured layers (TuxKeychain 4 vs 6), README describes another revision (Thelio Io: ATmega32U4 SATA backplane vs RP2040 fan/power controller), product page of another board (Tigard → DC27 badge; NoiseCard → ESP32 sound meter), licence on silk differs from the manifest (kitspace temp breakout, hum-temp-sensor, NoiseCard, Ferris).

## Sources

- Scripts and run order: [tools/research/board-descriptions/README.md](../../../tools/research/board-descriptions/README.md).
