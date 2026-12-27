# Closed forms against a second method

Scope: independent checks of the closed forms haslam prices layouts with. Results and validity limits: [verification-and-limits § 6](../../../../docs/topics/physics/verification-and-limits.md#6-closed-forms-by-regime-where-they-stop-being-valid). Model against model; nothing is measured.
Keys: closed-form checks, second method, boundary elements, nested filaments, sheet PEEC, half-bridge ODE

Run one from this directory with the haslam package's Python (numpy, scipy): `PYTHONPATH=../../../../haslam/src python line2d.py`. Each prints its table; seconds to about a minute, `slot_extrapolated.py` longer.

| Script | Checks | Row of the table |
|---|---|---|
| `line2d.py` | Hammerstad–Jensen L′ and C′ at zero and 35 µm thickness | strip L′ |
| `hot_loop.py` (`nested.py`) | `fastloop` loop inductance | hot-loop L |
| `via_strip.py` (`sheet.py`) | via self and image, ln(D/r) spreading, strip fed by one via | via, spreading, strip |
| `slot.py`, `slot_extrapolated.py` | added L of a slot or void under a track; the second extrapolates to zero pitch and is the one quoted | slot or void |
| `coupling.py` | K_L, K_C, NEXT, FEXT, loop decay over a plane | coupling |
| `edges.py` | overshoot closed form, L·I/t_i, dV/V | overshoot (same circuit), edge term, dV/V |
| `half_bridge.py` | overshoot budget with body diode and load current | overshoot (load current) |
| `pdn_target.py` | \|Z\| ≤ Z_t on 400 random rail networks | target impedance |
| `heat.py` | IPC-2221 and 2152 against finite volumes, via K/W, fin K₀ | track rise, fin |
| `cable.py` | Ott's field with its cap, Z_cm | cable |
| `loss_skin.py` | loss per mm at 2.44 GHz, slab skin factor F alone | feed loss, skin |
| `skin_filaments.py` | F alone and F/F₂ on two filaments per column, 0.15–3 mm tracks | skin (both rows) |
