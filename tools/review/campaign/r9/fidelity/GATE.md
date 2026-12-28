<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Saved-route fidelity gate

Run this check after native save, refill and restoration of the trusted project and rule files. Compare against the exact proposal given to the editor. For a projected edit this means the accepted projection. Store the original idea and projection separately so the model sees what changed.

Keep `gate9.py` and `realization9.py` in the same campaign directory. Use the campaign Python environment with the Haslam board parser on its import path. This is a host-side check. It does not import KiCad, solve fields, edit boards, or send data.

## Example for an ordinary trial

```python
from gate9 import current, feedback, gate

# src is the frozen starting board, dst is the submitted board.
# edit is the translated UUID request, checked against the opaque labels.
# summary includes native checks and submitted file hashes.
args = dict(
    editable=list(read(base / "loads.json")),
    preserve=read(data / "roles.json")["preserve_nets"],
    source_sha256=meta["files"][".kicad_pcb"],
    saved_sha256=summary["files"][".kicad_pcb"],
)
summary["fidelity"] = receipt = gate(src, dst, edit, **args)
if summary["native"]["clear"] and receipt["eligible"]:
    summary.update(selected="candidate", status="checked")
else:
    summary.update(selected="input", status="failed")

# Use this compact form in the next ordinary retry.
if not receipt["eligible"]:
    next_feedback["fidelity"] = feedback(receipt, meta.get("trackids"))

# At selection reconstruct args from the frozen receipts.
if summary["selected"] == "candidate":
    if not current(summary["fidelity"], src, dst, edit, **args):
        raise ValueError("missing or stale saved-route evidence")
    eligible["candidate"] = dst
```

Use trusted `meta`, the prebound rules and original permission manifest. Always verify the campaign's existing frozen file hashes and opaque-ID translation independently. A proposal cannot grant its own access. `current` checks receipt consistency against the two boards, both sidecar sets, request, permissions and mode. A digest detects drift and does not authenticate a file written by another actor. The receipt store must remain trusted.

For assisted trials use `assisted=True` only for the exact staged variant, using its hash-bound ID, parent and `edit` from the reviewed menu. Reuse `assisted=False` for the ordinary candidate. Use an empty request for the unchanged input. Gate every saved option before comparing or ranking it. If an already ranked option fails, rerun comparison on the eligible set or withhold that recommendation. Dropping a failed winner while leaving its scores and advice in the prompt would bias the choice.

## What a pass establishes

- Existing items keep UUID, net, lock and properties except exact approved widths or explicit supported removals. New segments, through vias and solid-zone definitions match a net-aware multiset on the editor's integer grid.
- Board setup and paired rules stay unchanged. Changes to protected zone fill polygons are refused. Unprotected fill changes are listed separately because native clearance clipping can shift a plane or isolate a terminal.
- `feedback` gives conflicting nets and millimetre positions when they can be located, with zero-based geometry indices for unique matches. Opaque labels replace native IDs when known. Only the first four issues are shown by default. The decision uses all issues.

This campaign supports the named-net KiCad 10 grammar, well-formed native saves, and the stated editor operations. Unsupported forms are withheld. It does not vouch for topology, copper islands, intended function, electrothermal performance, or fabrication. Retain native DRC, opened terminals, custom-rule, warning, mechanical, and independent electrical checks. A geometry that saved exactly can still be unusable.

```sh
python -m unittest test_gate9 test_realization9
```
