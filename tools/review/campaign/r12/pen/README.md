<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Direct drawing challenge

Use the [DRAW10 protocol](../../r10/DRAW10.md) for a new paired run. This is a local research harness. The lightweight reviewer itself needs no KiCad. The independent refill and DRC stages of this experiment require native KiCad.

The model supplies placements, polylines, vias and optional polygons. The first response is shared, then each branch has three more opportunities. The literal branch receives native diagnostics. The assisted branch can fit the supplied drawing to the same mechanical constraints, steer ordinary authored segments with their waypoints, reseat authored vias and see measurements of clean drafts. Neither branch gets automatic completion. A failed treatment preflight can fall back to the literal proposal for its one native evaluation. Invalid drawings consume turns.

Each branch retains every native-clean option. Multiple options trigger an anonymized nomination. A third nomination condition sees the same assisted proposals with only native feedback. Single eligible copies advance without another model session. Empty sets stay failures. The human board goes to the independent auditor only after nomination.

## Reproduction

Pin the repository revision, dependencies and Python environment for a run. Use the full research checkout with its host dependencies and an offline review wheel installed in a separate virtual environment. The seven-fixture inventory and its licensed source files must already be available locally. Use the upstream source exclusion check before new experiments. A local run binds the supplied inventory and verifies the file hashes. It makes no inference about prior exposure.

Set `PEN_FIXTURES` to the absolute directory containing `public.json`, `pins.json` and `data/<name>` from the R12 source freeze. Every row needs its original `name` and integer `seeds` of 8087 and 25229. Absolute data paths are derived from the new location. Pins map each subject to an `inputs` dictionary keyed by relative filename with SHA-256 values. Supply each original blank and blank project, matched sidecars, fixed anchors, roles, loads, checks, plan and human controls. Include all optional thermal and switching inputs used in the original freeze.

Set `PEN_WHEEL` to the absolute wheel path, `PEN_PYTHON` to the absolute isolated interpreter path, and `HASLAM_KICAD_CLI` to the native executable. Use a Linux host with GNU time and the same KiCad data environment throughout. From the repository root run the tests and create a new work directory.

```sh
P=tools/review/campaign/r12/pen
python -m pytest -q "$P/test_pen.py"
bash "$P/run12.sh" "$WORK" init
```

Set `PEN_SEAL` to the protocol digest printed at initialization. Retain that value independently. The manifest pins the researcher’s local paths, so two installations may have different protocol digests even with identical problem data. The shared first prompt digest in the recorded R12 challenge was `7b1a5caeccfc8bbdd37009f81e4df445c1605f9071c20f209929dada26db8a61`.

The harness contains no model client. Supply externally authorized, isolated Astra 6.3 responses from a local archive or separate controlled runner. Use `manifest.json` and `digests.json` in each spool. For each key keep the exact bytes of `queue/<key>.1.prompt` as `queue/<key>.1.in`. Store the response as `queue/<key>.1.json` with object fields `text`, `duration` in seconds and measured `usage` including input, cached input, output and reasoning output tokens. Reuse a response only for a byte-identical prompt. Keep transcripts and private ballot keys outside version control.

| Completed local responses | Run | Next spools |
|---|---|---|
| firstspool | `bash "$P/run12.sh" "$WORK" 1` | native02spool, help02spool |
| Both second draws | `bash "$P/run12.sh" "$WORK" 2` | native03spool, help03spool |
| Both third draws | `bash "$P/run12.sh" "$WORK" 3` | native04spool, help04spool |
| Both fourth draws | `bash "$P/run12.sh" "$WORK" 4` | votes |
| All emitted ballots | `bash "$P/run12.sh" "$WORK" 5` | Sealed nominations and audit manifest |

Preserve every failed trial. Never rerun an attempted native evaluation. Keep `votes/seal.json`, `audit_all.json` and `attempts.json` for independent scoring. The audit includes aliases and rejected compiled layouts. The attempts ledger carries all 112 charged opportunities including uncompiled failures. The status in this harness is provisional pending independent mechanical and electrical checks.

Use `fees.json` for costs while blinded. It omits outcomes. Physical billing counts the shared first responses once. Standalone charges include the same first call in each arm. Additional blind decisions reuse the assisted physical candidates. The largest measured child RSS is a process statistic. It cannot establish simultaneous machine RAM requirements. See `costs.json` and `delivery.json` only after selection is sealed and authorized for analysis.
