# Designs

Boards designed from plain-language briefs with [`haslamsynth`](../synth/README.md). Each folder has:

- `DESIGN.md`: requirements, hazards, trade study, calculations, parts, placement;
- `CONNECTIONS.md`: net tables and naming rules;
- `parts.py` and `design.py`: the circuit as code;
- `REVIEW.md`: an independent review and the designer's response, following the
  [design review checklist](../../../../docs/topics/workflow/design-review-checklist.md) (pin semantics of every
  mode/enable/strap pin, re-review after a part swap, vehicle transients, citations for every claim);
- `out/`: the generated KiCad 10 project, `<slug>.haslam_intent.json` (operating intent for haslam), BOM and
  `report.md`. Only `report.md` and `erc.json` are committed here; rebuild the rest with
  `haslamsynth build designs/<slug>/design.py -v` (deterministic up to the title-block date, `--date`).

Taking a design to a routed board: the stage table in [design-a-board](../../../../docs/agents/design-a-board.md#stages).

Parts already carded and cited (copy before re-reading datasheets), and parts rejected after reading: [BLOCKS.md](BLOCKS.md).

Write-up: [docs/research/llm-design](../../../../docs/research/llm-design/README.md).
Licensing: our files are GPL-3.0-or-later (docs CC-BY-4.0); the Phoenix Contact footprint in
`liion-balancer/footprints/` is copied from the KiCad library (CC-BY-SA-4.0 with the KiCad
libraries exception), see `REUSE.toml`.

Build counts: `haslamsynth build ... --no-kicad`, 2026-11-28.

| Design | What it is | Parts | Status |
|---|---|---|---|
| [rpi-mains-relay](rpi-mains-relay/) | Pi Zero 2 W switching six 120 V receptacles, one polycarbonate enclosure, on-board listed 5 V supply, hardware heartbeat watchdog | ~70 | Reviewed twice. Build: 0 errors; 4 blocking questions |
| [liion-balancer](liion-balancer/) | 13–16S home-pack active balancer: per-cell isolated flyback (LT8584) + ADBMS1818, hardware trips, BMS-OK enable | 448 | Reviewed. Build: **32 errors** (checks added since the review); 6 blocking questions |
| [leadacid-balancer](leadacid-balancer/) | 2–4 × 12 V lead-acid switched-capacitor balancer, MCU-free, fail-safe alarm | ~390 | Reviewed. Build: **1 error**; 4 blocking questions |
| [solar-small](solar-small/) | <= 10 W, 25 V solar charger for a 12 V lead-acid / 4S LiFePO4 battery: LTC3130 in RUN-hiccup mode, DAC-set charge voltage and panel point, LTC2959 coulomb counter, FireBeetle 2 ESP32-C6; taken through haslam place/route and physics scoring ([brief-to-board](../../../../docs/topics/workflow/brief-to-board.md)) | 68 | Build: 0 errors; routed clean at 120 x 90 mm (one seed), never width-checked; not reviewed |
| [prius-solar-mppt](prius-solar-mppt/) | 2017 Prius Prime roof solar: 2 × 32 C60 strings, MPPT, isolated step-up into the Li-ion pack, car on or off, current-capped, 3-layer OV; main and battery-end boards | 485 | Reviewed. Build: **323 errors** (checks added since the review); 6 blocking questions |
| [obd-solar](obd-solar/) | OBD-II plug-in: 13-24 V panel MPPT trickle charge of the car battery (CN3767, comparator-gated reverse block), USB-C PD 5/9/12 V (LTC3115-1 buck-boost, STM32G071 UCPD), ~12 uA standby; the end-to-end pipeline test ([FRICTION.md](obd-solar/FRICTION.md), [handoff/](obd-solar/handoff/README.md)) | 91 | Reviewed (1 blocking, 7 major; B-1, M-1 fixed). Build: 0 errors; routed and evaluated, power widths still too narrow; 2 blocking questions |
| [bme280-array](bme280-array/) | 16 x BME280/BMP280 on one I2C port (TCA9548A), any host 1.8-12 V (MOSFET translators, TPS63900/TPS629203 dual-path 1.8 V rail, TPS3700 selector), sensor field thermally isolated by a SlotBarrier; the end-to-end test behind FRICTION.md (63 friction points, their fixes) | 90 | Build: 0 errors; routed clean, fab package in `fab/`; not reviewed |

"Checks pass" means 0 errors, a clean KiCad ERC, and a schematic netlist identical to
the design. Remaining check findings are waived with written reasons in `out/report.md`.

**None of these is ready to fabricate.** Each has blocking questions that only the owner, an
installer or a certification body can answer, listed in its `out/report.md`. They have not
been simulated in SPICE, built, or reviewed by a licensed engineer.
