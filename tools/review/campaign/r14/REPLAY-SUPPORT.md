<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Topology replay and parity checks

[replay_support.py](replay_support.py) runs the frozen topology selector
with private bindings for the read path, per-pitch mesh lookup and output.
A prior group's ranking and chosen pitches are never imported. The target
group repeats the full eligibility and selection logic. Every donor needs a
trusted file digest, valid packet checksum, matching code, field plan,
geometry and ordered group lock. The selector must reproduce its complete
trace. The lookup key includes the job lock, human-source flag, authoritative
PCB and island hashes, geometry, plan, selector and pitch. Conflicts abort.
Transient mesh errors are excluded. File digests require a trusted source.

[scalar_claim.py](scalar_claim.py) optionally specializes an in-range scalar
cell claim. The original layer-sized ownership-change mask can contain
only that cell. A change invalidates its two stored faces and the preceding
x and y faces where present. Label and metadata changes follow the original
method. Other calls use the original code. Source pins are enforced.

Use the matching frozen referee environment with assertions enabled, sealed
inputs and a separate output directory. For parity against a completed study,
supply the SHA-256 of each original support file from trusted receipts.

```bash
python "$campaign/replay_support.py" "$plan" "$target" "$board" \
  --donor "$prior" "$prior_sha" --compare "$target_sha" \
  --scalar-claim > "$out/parity.json"
```

Omit donors for a fresh run and omit `--scalar-claim` to use the stock mesh.
Compare `decision_sha256` across runs. Every deterministic field must agree.
The audit packet records the wrapper and optional specialization hashes,
hit provenance and new timing. It carries `independent_grade=false`. Keep it
outside the primary support directory. Any separate secondary study using
the specialization must disclose its provenance and retain all holds.

## Validation

Archived R13 checks compared both Humidity layouts at all six studied
pitches. All twelve serialized mesh states, topology records, bridge and
via data and passed or held diagnostics matched. Paired warm mesh setup
took 35.79 versus 12.35 CPU seconds on one worker. Five invalid calls
matched in exception and state, and 4,400 synthetic state updates agreed.

| R13 target | Prior groups | Reused diagnostics | Identical deterministic decision digest |
| --- | --- | ---: | --- |
| Second Humidity | Primary | 4 / 4 | `31101fa0e5d578a0491863051a9e9a360bf3f03c040677747ec250e19833bbc2` |
| Delta Flyup | Second and primary | 4 / 4 | `fd701c89b1a3548019823386d6f0696170a3481984867d5b20413895dd067304` |
| Diagnostic Humidity | Primary | 4 / 12 | `772926953a69e28041e72ebdf81c7b78c884f84d66e43198faac4ab9a4810fd9` |

Twelve damaged, incomplete or contradictory receipt cases were rejected.
Timings depend on the host and the geometry. These checks concern topology
selection only. They neither measure nor accelerate a downstream field solve.

| Audited file | SHA-256 |
| --- | --- |
| replay_support.py | `5d7304e53f9aed07926cc956eb57f4b17e4ad7b0926ae0928adcd91152a85e86` |
| scalar_claim.py | `d413ac2d15789fa1c845c4241ece2b1b88bf6136b89a417567cfdf5c282da446` |
