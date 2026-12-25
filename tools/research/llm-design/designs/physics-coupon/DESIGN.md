# Physics coupon: two passive 4-layer boards that test haslam's inductance and heat numbers

Scope: what the two boards hold and why, the uncertainty that decided it, prediction methods, stackup and order settings, price estimate, how to regenerate. Not here: registered numbers -> [predictions-2026-12-24.md](predictions-2026-12-24.md); measuring -> [TEST.md](TEST.md); the wider coupon panel (return band, stitching, coupling) -> [validation-coupons](../../../../../docs/topics/physics/validation-coupons.md).
Keys: physics coupon, validation board, loop inductance twins, diagonal track, 3-cell threshold, plane slot, decap mounting inductance, trace heating, meander heater, shunt-through, 4-wire, JLC04161H-3313, Gerber inner layers

**Status: designed and exported, not ordered, nothing measured.** No order, account, quote or upload was made. Not reviewed by a person.

## 1. What it decides

| Question | Structures | Competing answers | Bench separation |
|---|---|---|---|
| Does loop L depend on a track's angle? | D45 against S050 | 1.00 by symmetry; main at 0.25 mm pitch 0.42 to 0.43 | 25 sigma |
| Does L jump where a track becomes 3 cells wide? | S070, S080 | S080/S070 0.91; main 0.71 to 0.81 | 4 to 8 sigma |
| Does a 0.3 mm plane slot cost inductance? | SL03 against S050 | 1.32; main 1.00 to 1.28, by where the raster falls | up to 10 sigma |
| Does a plane under a track cool it? | T2, T4 against T0 | 0.53 and 0.75; IPC-2152's one-trace fit has no plane term: 1.00 | 22 and 9 sigma |
| Return on the next plane down | H3 against S050 | 3.5; plate formula without fringing 13.9 | 57 sigma |
| What does a 0402's mount cost? | DEND, DFAR, DSIDE, DBOTH | 1.30 / 1.92 / 1.16 / 0.70 nH; haslam 2 to 16 % lower | **not separated**, see below |
| Film coefficient and laminate spreading | P0, P2, P4, T0 | one h for all | a fit, not a verdict |

- **Two solver faults need no board.** D45/S050 is 1 by symmetry and the slot's cost is common to every method tried. The measurement confirms the bench and gives a number to cite; it is not needed to accept the fix. The fixed solver (branch `audit/em-raster-invariance`) already reads 1.01 and 1.29.
- **The decap mounts do not separate today's solvers.** The independent value still moves 3 to 9 % with its mesh, so its lead over haslam is within 1 to 2 combined sigma as ratios. They stay because no measured mount inductance exists anywhere in the project, and the bench can tell the four apart by 3 of its own sigma or more (DSIDE from DEND only just).
- **IPC-2152 against the plane** is the result most likely to change a rule: width laws in use ignore the plane.

## 2. Boards

Both 100 x 100 mm, 1.6 mm, 4 layers. Geometry: `structures.py` only. Pictures: [EM](fab/physics-coupon-em-top.png), [TH](fab/physics-coupon-th-top.png).
Two boards, not one panel: the thermal cells need the area, and no plane may join them.

**EM** (`fab/physics-coupon-em.*`): each structure is a tee between two U.FL launches, the DUT on its stem. Two-port shunt-through reads the impedance from the tee to ground, so launches, connectors and cables drop out to first order, and the same pair of connectors gives a 4-wire DC reading of the DUT.

| Name | DUT | One factor against |
|---|---|---|
| S050, S050R | 25 mm x 0.5 mm track on L1 over solid L2, tied to it at the far end | reference; repeat in the far corner |
| D45 | S050 turned by 45 degrees, launches included | S050: angle |
| S070, S080, S300 | 0.7, 0.8, 3.0 mm wide | S050: width. S300 also gauges the prepreg height without needing Dk |
| SL03 | 0.3 x 10 mm slot in L2 across the middle | S050: slot |
| H3 | L2 cleared under the track, L3 is the return | S050: height, 0.10 to 1.38 mm |
| DEND | L3 power patch, copper strap in place of an 0402, one via beyond each pad | reference mount |
| DFAR, DSIDE, DBOTH | 1.5 mm more track per side; vias beside the pads; two vias per pad | DEND; DBOTH against DSIDE. The power via keeps one distance from the ports |
| DPART | DEND with real 0402 lands (0 ohm, then 100 nF) | DEND: the part itself |
| OPEN, DOPEN, SHORT, LOAD | through, bare patch, tee tied to ground, 0402 of 1 or 49.9 ohm | calibration |
| RS1, RS2, RS3 | 4-wire strips 1 x 20 mm on L1, L2, L3 | copper thickness |

**TH** (`fab/physics-coupon-th.*`): six cells of about 48 x 31 mm, thermally separated by milled 1.6 and 2 mm slots. T0, T2, T4: a 1 x 39 mm track, taps 24 mm apart, over nothing, a floating plane on L2, or one on L4. P0, P2, P4: the same with a 10 x 10 mm meander (0.15 mm track and gap) that is heater and thermometer at once. No part is soldered but wires.

## 3. Uncertainty first

`uncertainty.py` draws every error; the inputs (`ERR`) are assumptions until TEST.md step 0 replaces them.

| Source (1 sigma) | Value | Basis |
|---|---|---|
| VNA scale after the on-board 1 ohm | 1.5 % | 1 % part read with a DMM |
| Connector mating | 0.6 % each | assumed 0.05 dB |
| VNA floor / leakage | -70 dB / -75 dB | sellers' figure, unverified / assumed |
| Prepreg height, board / place to place | 5 % / 1.5 % | JLC's 10 % impedance tolerance / assumed |
| Etch bias, common / local | 20 / 5 um | JLC's 20 % width tolerance on 0.2 mm / assumed |
| TCR of plated copper; ambient; film, day / run | 2 %; 0.1 K; 15 % / 5 % | assumed |

Result: single inductances 2 to 6 %, single temperature rises 8 to 10 %, ratios on one board 2 to 6 %. **So ratios decide, absolute values do not**, until the shared height, width and film have been measured.

Dropped, because the bench could not tell the answers apart:

| Structure | Why |
|---|---|
| Heater with an isolated plane and antipads (report 13, block C) | a 0.15 mm gap round a 12 mm patch is about 2.4 K/W of laminate against 50 K/W in all: 5 %, near 1 sigma |
| 1.0 mm slot | main and the reference agree within 2 sigma; the 0.3 mm slot asks the same question |
| Second angle (26.6 degrees), return on L4 | the first adds nothing to D45, the second nothing to H3 |
| 50 ohm line | tests Dk, which no comparison here needs |

## 4. Predictions

| Column | Method |
|---|---|
| `main@p` | haslam 4ffcc11ed: the finished KiCad file through `BoardMesh` and `em.solve` at raster pitch p, three raster alignments; heat through `em.thermal` at h = 10 |
| `fixed@p` | the same from `audit/em-raster-invariance` at 220797b3f |
| `independent` | `peec.py`: dense partial elements on a graded grid that follows every copper edge, no haslam code. `heat3d.py`: 3-D finite volumes of the whole board with textbook convection and radiation |
| `ipc2152`, `plate`, `via_count` | the simple rules in use |

Checks of `peec.py`: a via ringed by return vias within 3 % of the coaxial formula; S050 4.36 nH against 4.30 from a separate 2-D filament solver (0.172 nH/mm at 30 MHz). Its decap values come from a lossless solve. `heat3d.py` moves under 1 % when its grid is halved.

Limits: launches are not in `peec.py`; the parts on LOAD and DPART have no prediction; haslam's pitch of 0.0625 mm, its hot-loop default, was not run. The net ties are joined cell by cell for haslam, since shorting their pads would remove the pads' own inductance (0.2 nH on an 0402 strap).

## 5. Fabrication

**Order settings:** [JLC04161H-3313](https://jlcpcb.com/impedance) (read 2026-12-24): L1 35 um / 3313 prepreg 0.0994 mm, Dk 4.1 / L2 15.2 um / core 1.265 mm, Dk 4.6 / L3 15.2 um / 0.0994 mm / L4 35 um. 1 oz outer, 0.5 oz inner, 1.6 mm. **Name this stackup in the order**: the default for 4 layers may be another, and every loop scales with the prepreg. No impedance control, no via filling, tented vias, any finish. Turn off "remove unused pads" and copper balancing (thieving): added copper changes the results. L3 and L4 of the EM board are nearly empty; if the fab asks about warp, do not accept added copper under the structures.

**Checks done:** KiCad 10.0.7 DRC with JLC's multilayer limits: 0 errors, 0 warnings, 0 open items on both. Two checks are switched off in the project: missing library links (the ties and wire pads are generated) and isolated copper (the thermal planes float on purpose). `export.py` takes the copper layers from the board and reads the archive back; both hold L1 to L4, masks, silk, outline and plated drills. The repo's `fab_outputs.py` at this commit leaves inner copper out, so it was not used.

| File | Content |
|---|---|
| `fab/*-gerbers.zip` | Gerber X2 and Excellon, ready to order |
| `fab/*-fab.json` | DRC summary and layer check |
| `bom.csv` | parts per board and per bench |

**Price, an estimate and not a quote** (public pages read 2026-12-24, USD):

| Item | Estimate |
|---|---|
| Boards: 2 designs x 5 pieces | 4 to 40. JLC [advertises](https://jlcpcb.com/ads/pcb-manufacturer-comparison) 5 pieces of 1 to 4 layers at 100 x 100 mm "from $2.00", with a coupon; another of its pages limits that offer to smaller 4-layer boards |
| Shipping | 15 to 30 (assumed) |
| 102 U.FL receptacles (3 EM boards) | 11 to 20 ([LCSC C88373](https://www.lcsc.com/product-detail/C88373.html), about 0.11 to 0.20 each) |
| Resistors, jumpers, capacitors, wire | 5 (assumed) |
| 4 pigtails, 2 attenuators, ferrites | 25 to 50 (assumed) |
| **Total without instruments** | **about 60 to 145** |

Instruments: NanoVNA-H4 60 to 190 (audit report 13, retail snippets); the 6.5-digit DMM is best borrowed. Work: about 3 to 4 days.

## 6. Regenerate and reuse

```bash
export HASLAM_KICAD_WRAP=...                       # as in bench/README.md; PY has numpy, scipy, numba
$HASLAM_KICAD_WRAP python3 panel.py fab            # structures.py -> two filled KiCad boards
python export.py fab/physics-coupon-em.kicad_pcb fab
PYTHONPATH=<haslam>/src PY predict_haslam.py em fab/physics-coupon-em.kicad_pcb main.json --pitch 0.25 0.125
PY peec.py S050 --refine 0.8 > out/peec-S050-0.8.txt
(echo "#film"; PY heat3d.py; echo "#h10"; PY heat3d.py --h 10) > heat3d.txt
PY collect.py DATE . fab out heat3d.txt main=main.json:th.json
pytest test_coupon.py
```

Another stackup, width or structure is an edit of `structures.py`: the board, both solvers and the uncertainty follow it. New boards need a new dated prediction file; the old one stays.
