# Ranking moves when currents redistribute

Stage 03 experimental follow-up. The search must keep the incumbent. Nothing
here edits the production router, operating limits or default score.

## Decision sequence

1. For an unlocked two-net SMD on refilled copper, call
   `port_pose.translations(board, fills, fp, offsets, permissions=policy)`.
   Obtain the policy from `assembly.permissions`. Only price offsets with
   empty rejection lists. Preserve both sides of the footprint and every
   fixed courtyard. Never infer a bypass from a reference prefix.
2. Build one Stage 08 ContactSheet per disjoint conductor. Supply the
   existing fixed contact polygons first and an incumbent wetting polygon
   last. Use an explicit interface resistance in Ω mm². Build a
   `port_moves.SiteBank` per sheet. Each row of drives is a balanced unit
   current pattern in physical pad order. Match rows across sheets,
   reversing return current. The last column is the moving land.
   `add_mask` registers alternative wetting polygons without bonding them
   together. Candidate sites can overlap each other. Fixed contacts cannot.
   The board metal must cover each candidate. This model assumes separate
   ideal terminal nodes with no series leads inside the bank.
3. Match each legal pose to a sequence of site keys, one per bank.
   `rank_poses(banks, poses, incumbent, cases)` screens with two projection
   steps and reprices the incumbent and two alternatives with exact film
   elimination on the same mesh. Refined results come first. Read
   `prediction.delta["loss"]` in W relative to the incumbent at the same
   precision. Negative means a reduction in worst loss over supplied cases.
   Inspect every `change_W` too. Never trade away a hard limit.
4. Rerun placement legality, route, refill, DRC, opens, assembly, exit
   checks and unrelated paths. `port_pose.refill_review` invalidates the
   fixed-metal approximation on gains or losses above 1 µm² per net/layer.
   For changed geometry use Stage 07 host_portfolio.neighbors with
   neck_profile.displaced and require explicit net-specific review.
   Always rebuild after adoption.
5. Use `refill_ports.extract` on before and after layouts, with matched
   physical pad UUID pairs and any extra floating electrodes named explicitly.
   All other SMD pads remain foil. PTH pads are ideal bonds. Unknown package
   ties, detailed hole resistance and assembly need independent checks.
   Stage 12 terminal_model enables one solve per column. The standalone
   implementation uses polarization with signed branch consistency checks.
   Pass maps from requested pitch to ordered conductor lists to
   `refill_ports.review`. Repeated node counts, mismatched ports, worsened
   nets, overloaded barrels and missing gain block promotion. Different
   counts alone do not prove convergence. Require mesh and tolerance studies.
6. Keep all thermal and operating gates. A local score alone is never an
   efficiency prediction. Do not add these losses to overlapping Stage 12
   Export or Stage 04 thermal terms.

## Physics and integration

The contact terminal is eliminated exactly into a distributed load and a
positive semidefinite zero-net shunt D. The no-shunt approximation is an
upper bound for fixed injections. With G the fixed-sheet inverse and V
the distributed-load solution, the local correction to port resistance is
`-V.T @ inv(I + D @ G) @ D @ V`. A smaller trial space spanned by V,
GDV and subsequent responses captures edge crowding without solving for
every local node. The upper bound need not survive a change in source split.

The standalone solve accepts (dc, pulse, external, fixed). DC is a real
current vector. Each AC row is an RMS phasor. The first m columns share
the pulse, remaining fixed columns represent imposed currents. External
is an h by m complex series impedance array in Ω, excluding the copper.
The response gradient includes the implicit derivative of KVL. Candidate
resistance matrices must use the same ordered basis. The external branch
loss excludes DC and is separate from sheet and contact loss.

Prefer Stage 12 J112-source for boost polarity, correlated external loops,
harmonic tail checks and continuous source inductance bounds. Pass its
resolved solution object and winding current to `cycle_response` without
reordering columns. `contact_map` uses polarized heat packets from Stage 08
to report W and dW per unit log conductance at each interface sample,
including global current redistribution. This derivative is local to an
existing film. Never extrapolate to a disappearing contact. The derivative
uses resolved harmonics only. Check omitted caps and source evidence.
`contact_heat.harmonic_partition` preserves quadratic heat using real
equivalent states. Provide the same group order and pass incremental arrays
to Stage 04 heat_headroom only after removing duplicate sources. No peak
current, actual waveform, temperature coefficient or tail credit follows.

## Reproduction

Use kit Python with haslam/src and tools/research/elastic on PYTHONPATH.
The bench and probe need the Stage 08 contact modules from 212f70ca or
later. Prefer 990aeca3 or later to preserve voids. The optional cross-tests
use Stage 12 4328a20c and Stage 04 2c965a65. Preserve the signed_dc,
terminal_model and section_model solver flags and their cache keys when
combining trees. No solver edits are required for the standalone bank.

```bash
python -m pytest -q haslam/tests/test_stage_port_moves.py
python tools/research/elastic/stage_port_bench.py parallel {100..119}
python tools/research/elastic/stage_port_bench.py flip {100..119}
python tools/research/elastic/stage_port_bench.py slots {200..223}
python tools/research/elastic/stage_port_probe.py "$BOARD"
```

Compare the argmin of each coarse score vector with the fine direct
vector for the same family and seed. The local probe selects movable
C-prefixed two-pad SMDs on intact pours as *geometry samples*. Its
artificial probes, 35 µm foil and RLC scenarios test ranking only. Its
guarded result excludes mechanical conflicts. It does not write KiCad
boards or infer their operating conditions.

## Comparing source assumptions

Use `refill_ports.supply_table(rail, ground, buck=True, omitted_cell_caps=missing)`
with paired patterns in Stage 12 column order for its replay and source_band
routines. A separate pulse-only experiment may set `pulse_only=True` and
supply only external and local columns. This inserts a zero winding response.
Never confuse this experiment with a full Cycle or Export analysis. Use
the same terminal roster for ablation, preserving unused floating lands.
Check both mesh counts and physical stack choices. Compare upper and lower
interval endpoints across the same material, RLC and waveform scenarios.
A maximum source current does not bound each individual via.

The placement study compared the same 12 alternatives per fixture. The two
primary families cover 40 geometry cases built from 20 paired seeds, not 40
independent board projects. The frozen-current derivative selected the fine
minimum 16 times, the redistribution-aware derivative 33 times, and local
exact elimination on the coarse mesh 40 times. On 24 further slotted cases,
two projection steps matched all 24 fine choices. The fine-mesh median time
for all 12 two-step projections after setup was 0.091 s versus 0.689 s
for exact elimination and 2.079 s for fresh reassembly. Median setup was
0.428 s. These figures exclude the RLC sweep and layout validation. Screen
rank agreement is not evidence of whole-board improvement.
