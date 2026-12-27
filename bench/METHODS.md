<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# haslambench methods: adapters, sandbox, manifests, PCBWorld boards

Scope: the built-in adapters, running an external tool and the sandbox it runs in, the board manifests, rebuilding PCBWorld's routing baseline, known limitations. Not here: a first run -> [README](README.md); scoring -> [SCORING](SCORING.md).
Keys: adapter, `--command`, `reference`, `noop`, `freerouting`, `human-freerouting`, bubblewrap, `METHOD_ENV`, `--sandbox-net`, manifest, `pcb_sha256`, PCBWorld D3, `prepare-dir`

## Adapters

| Adapter | What it does |
|---|---|
| `reference` | The human layout: original copper (route) or original placement (place) |
| `noop` | Returns the task input unchanged (lower bound) |
| `freerouting` | Specctra DSN → the pinned Freerouting (the fork, our control; `-mt 1`, analytics off, per-attempt pass schedule, neck-down off, board edge/hole clearances passed, DSN widths clamped to the board minimum) → SES with placement block stripped → import |
| `freerouting-stock` | Same round trip with Freerouting's default settings; for explicit, deliberate use only (stock 2.5.0 is no longer a control) |
| `human-freerouting` | Freerouting on the human placement: the baseline of `joint` and `joint-fixed` |
| any name + `--command` | External tool; template placeholders `{input} {output} {workdir} {kind} {attempt} {timeout}` |

Example external router: `haslambench run --adapter myrouter --command "python my_router.py {input} {output}"`.
The tool reads `{input}` (a `.kicad_pcb` with its project files beside it) and writes `{output}`.

**Sandbox.** `--command` methods run under bubblewrap (`bwrap`, 0.5 or later):
- no network;
- a private `/tmp`, `/var/tmp` and `/run` (no unix sockets to services outside: the user's systemd and D-Bus, Docker, podman); only the file `/etc/resolv.conf` points to is shown again;
- a home directory that shows only the haslambench tool cache (`HASLAM_HOME`), the current directory and any `--sandbox-ro PATH`;
- the workdir's tasks and results hidden, plus anything in `HASLAM_SANDBOX_HIDE` (colon-separated);
- only the attempt's own work directory writable, plus the method's own step-cache directory: with an absolute `HASLAM_STEP_CACHE`, a subdirectory of it named by the hash of the method's command, so a method replays only its own earlier steps, never another method's (nothing authenticates an entry);
- an environment of only the names in `METHOD_ENV` (`adapters.py`): `PATH`, `HOME`, the locale, the tool locations from `env.sh`, the job settings haslamres pins (`KICAD_CONFIG_HOME`, `JAVA_TOOL_OPTIONS`, `HASLAM_DRC_TIMEOUT`, `APPTAINER_BIND`), `HASLAMQ_CPUS`, `HASLAM_DEADLINE` and the step cache. Credentials and other settings of whoever started the harness stay out; a method's own settings go in its command. `run.json` lists the names (`adapter.sandbox.env`).

A method can't read the human layout it is scored against, download it, or touch other attempts. On timeout the whole sandbox is killed. `--sandbox-net` allows network access, for LLM methods. `--no-sandbox` turns the sandbox off; the report then marks those attempts as unsandboxed.

## Manifests

`bench/manifests/*.jsonl`, one board per line: `id`, `repo`, `commit` (40-hex),
`pcb_path`, `license` (required), plus `pcb_sha256`, `license_tier`, stats and
`tags`. Boards are never redistributed; only manifests are committed
(CDLA-Permissive-2.0).

- `candidates.jsonl`: the 297-board benchmark set.
- `wide.jsonl` (13,475) and `wide-noncommercial.jsonl` (843): the second sourcing pass,
  see [wide-board-corpus](../docs/topics/data/wide-board-corpus.md). Filter with
  `--tiers` and `--tags` (e.g. `--tags drc-clean`); `host-robots-restricted` marks rows on
  hosts whose robots.txt disallows raw/git paths.
- `pcb_path` may be an Eagle/Allegro `.brd`, Altium `.PcbDoc`, PADS `.asc` or CADSTAR `.cpa`;
  `fetch` converts it with `kicad-cli pcb import` and `pcb_sha256` stays the upstream hash.
- Rows with `archive_sha256` and `commit: null` are downloads (zip, tar or a single file),
  pinned by that hash.

## PCBWorld's routing baseline

PCBWorld's D3 boards are PCBench boards run through PCBWorld's own chain: KiCad 5→9.0.8 conversion, DRC repair, guide generation. Build them with that chain, then import them:

```bash
# in a PCBWorld checkout (https://github.com/LGAI-Research/PCBWorld); builds its KiCad engine
export PCBWORLD_DATA_ROOT=$PWD/var/datasets
bash tools/quickstart/prepare_pcbench.sh --workers 16
# back in this repo
haslambench --workdir haslam-d3 prepare-dir --dir $PCBWORLD_DATA_ROOT/pcbench/exacad_sorted \
  --board-glob processed_v9_guide_v3.kicad_pcb --only @bench/suites/pcbworld-d3a-test.txt --kinds route -j 16
HASLAM_FREEROUTING=<a Freerouting release> haslambench --workdir haslam-d3 run --adapter freerouting --passes 10 -k 5 -j 16 --name fr-release-mp10
```

PCBWorld published Freerouting 2.1.0 `-mp 10` at 0.80 (D3-A) and 0.78 (D3-B) clean-pass @5. Our scoring re-saves boards with KiCad 10 and uses each board's own severities. Expect close but not identical numbers; report both.

## Known limitations

- KiCad 10 SES import deletes unlocked copper and applies placement. The adapter strips the SES placement block, and route tasks start without copper.
- Freerouting necks tracks down below the board's minimum width near fine-pitch pads and shrinks some to 75% to meet edge clearance; the `freerouting` adapter disables neck-down, but edge-driven shrinking remains (KiCad flags it as `track_width`).
- The `freerouting` adapter passes no seed, so best-of-k varies the pass count (`-mp` 10, 20, 30, ...).
- `inside` uses pad centres against the board outline. Courtyard-vs-edge overhang is not checked.
