# Test procedure

Scope: measuring the two physics coupon boards: order of work, wiring, settings, formulas, what decides each comparison. Not here: geometry, uncertainty and price -> [DESIGN.md](DESIGN.md); registered numbers -> [predictions-2026-12-24.md](predictions-2026-12-24.md).
Keys: physics coupon, shunt-through, NanoVNA, U.FL, 4-wire, TCR thermometer, blind measurement, 1 ohm reference

Status: nothing ordered, built or measured. The person measuring should not read the predictions first; give them this file, the boards and structure names only.

## 0. Before anything

1. Commit the predictions and the analysis (this folder) before the boards are ordered. Do not change them afterwards; add a new dated file instead.
2. On arrival, record the fab's stackup report if there is one. Section one spare board (or have it done) through S050 and RS2: prepreg height, copper thickness, finished width. This removes the largest shared unknown.
3. Repeatability first: on one structure, disconnect and reconnect both cables ten times; heat one cell five times on different hours. Replace the assumed values in `uncertainty.py` (`ERR`) by these, rerun it, and drop any comparison that falls below 3 sigma **before** looking at its result.

## 1. EM board, DC (DMM, about 1 hour)

1. RS1, RS2, RS3: force 0.5 A through F1-F2, read S1-S2, both polarities, average. R per square = V/I x w/20 mm (w nominally 1 mm). Note the board temperature.
2. Every loop: force 0.5 A into connector 1's centre against its shell, read the voltage between connector 2's centre and shell. This is a 4-wire reading of the DUT, because connector 2's launch carries no current. With RS1 it gives each track's real width; do the same comparison for S050, S070 and S080 to get the etch bias.
3. LOAD: read the soldered 1 ohm resistor the same way. This value is the VNA's scale reference.

## 2. EM board, VNA (NanoVNA-H4 or better, about half a day)

Setup: 10 dB attenuator on each port, two 100 mm U.FL-SMA pigtails, a clip-on ferrite on each cable against the braid loop, cables taped down. 1 to 300 MHz, 401 points, narrowest IF bandwidth, 16 averages, 30 min warm-up. Solder the 34 connectors and check each for shorts.

1. Two-port response: connect OPEN (the tee without a DUT) and store it as the through, S21t.
2. In random order, with S050 again after every five structures: record S21 of each loop, SHORT, LOAD. Do the D-structures the same way, with DOPEN as their through.
3. Shunt impedance: `r = S21/S21t`, `Z = 25 ohm x r/(1 - r)`. Valid while the DUT is short against the wavelength; the correction for a 25 mm line shorted at its end, `Z x (beta l)/tan(beta l)`, is under 0.5 % at 100 MHz.
4. Scale: LOAD (1 ohm) must read its DC value within 3 % at 5 MHz. Divide every Z by the ratio found.
5. Subtract SHORT's Z from the loops. **Do not** subtract it from SL03 - S050 style differences, where it cancels.
6. L is the slope of Im Z over omega between 10 and 100 MHz (weighted fit); report 30 MHz and the scatter. If L changes more than 5 % across the band beyond the skin effect, find the cause before using the number.
7. Repeat on three boards. Fit with the board as a random effect; the within-board scatter comes from S050 against S050R.
8. DPART: with a 0 ohm part, then a 100 nF part (above its series resonance). Neither has a registered value; they give the part's own contribution over DEND.

U.FL receptacles are rated for about 30 matings: plan the repeats, and keep one board unmated.

## 3. Thermal board (6.5-digit DMM, bench supply, about 1.5 days)

Setup: board horizontal, top up, on three nylon points at the rim, at least 100 mm from any surface, in a box of about 300 mm that stops draughts but is not sealed; a thermocouple beside the board, 50 mm away. Force wires AWG 24 to F1/F2, sense wires AWG 32 to S1/S2, both leaving straight up. One cell at a time.

1. Reference: with the board at ambient for 1 h, read R0 at 0.5 A (T cells) or 0.1 A (P cells), both polarities, within 10 s of applying the current. Note T0.
2. T cells: 3.00 A. P cells: adjust the current until V x I between the taps is 0.50 W. Wait until R changes by less than 0.05 % in 5 min (about 20 to 30 min). Read V, I, ambient.
3. Rise = (R/R0 - 1) x (1/0.00393 + T0 - 20) - (Ta - T0), temperatures in C.
4. TCR check, once per board: read all cells' R0 in a room or box at two temperatures at least 15 K apart. This replaces the 2 % assumption for plated copper.
5. Order: T0, P0, T2, P2, T4, P4, then T0 again. Repeat the whole set on a second day and turn the board upside down once (it separates the film coefficient from the laminate).

## 4. Reading the result

- Compare ratios first; absolute values second, after the shared quantities (width, prepreg height, film coefficient) have been measured or fitted. Fit nothing before the ratios are written down.
- A prediction is refuted when it lies more than 3 sigma from the measurement and another registered prediction lies within 2. Both outside: the coupon's own model is incomplete; say so.
- D45/S050 is 1 by symmetry whatever the solver. If it does not measure 1 within its uncertainty, the bench is wrong, not the physics.
- LOAD, OPEN, SHORT, S050R: these judge the bench. If LOAD is off by more than 3 %, or S050R by more than 5 % from S050, stop and repair the setup.
