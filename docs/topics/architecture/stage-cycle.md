# Cycle-averaged copper and converter stress

This opt-in companion to [operating cases](stage-operating-cases.md) asks whether
a proposed escape actually improves an isolated converter under its assigned
output demand. Run from the checkout with the normal research environment,
the source board, and the synthesis document with its adjacent work directory.

```sh
python tools/research/elastic/stage_cycle.py stage.json trial --index 0 --fine --sweep
python tools/research/elastic/stage_cycle.py stage.json move --direction east --reach-mm 2 --amps 2 --fine --dense
```

Use a fresh destination. The optional move is for generated stages with a free
external approach only. Direction specifies the track from the winding pad
in board coordinates. It does not enforce a parent-side corridor. The writer
adds a full-width straight segment and retains existing branches, locks and
the original board. Inspect dangling stubs and recheck integration before use.
The exit description retains historical current and routing estimates.
Read the solved currents and widths in each point for the stress results.

Every evaluation checks membership, positive widths, uncached KiCad DRC,
connectivity and exit access on the refill. A rejected run fails and records
the diagnostic for model or geometry errors in rejected.json. Discard partial
results on any failure. A successful run produces cycle.json with the original
operating point, separate loop quote, time, memory high-water mark and results.
Use the recorded thermal pitch, since a mesh budget may enlarge it. Dense
halves the sheet solver's requested fine spacing from 0.125 to 0.0625 mm.
Sweep varies winding DCR at both ambient conditions as sensitivity only.

## Model

Accept a single integrated synchronous buck, a high-side buck with a catch
diode, or an integrated-switch boost with a
separate rectifier, unique rail exits and one identified loop capacitor.
Positive terminal current enters the sheet. A is the inductor path during
freewheel or charge. B transfers the switch current to the opposite port.
C closes B locally through the capacitor. Treat the opposite port as buffered,
the inductor-side port as carrying triangular ripple, and the return as shared.
Use the actual loop pad identities. Auxiliary pads sharing a net are not
automatic power terminals.

Let I be mean winding current, r its peak-to-peak ripple, s the binary
conduction state and k the fraction spent at s = 1. Thus k is duty for a buck
and one minus duty for a boost. At instantaneous winding current i, injection
is A i + B k I + C (s i − k I). With fixed linear sheets the Joule heat map Q
is quadratic. Both intervals have the same conditional mean and variance.
The exact cycle average under these assumptions is

    I² [(1−k) Q(A) + k Q(A+B) − k(1−k) Q(B)]
    + I² k(1−k) Q(C) + r²/12 [(1−k) Q(A) + k Q(A+C)].

Five unit solves suffice. Retain zero-current boundary sites so polarization
uses identical contacts. Rebuild all maps for any geometry, fill, contact,
stackup, layer, port, mesh or rule change. Reuse the thermal factorization
only inside one point with fixed contacts, sinks, convection and domain.

Iterate input current until input power less delivered power matches the
temperature-adjusted sheet, winding, switch, edge and rectifier heat to
10 microwatts. Ripple uses an approximate triangular volt-second relation.
Check both the outer power residual and the internal thermal energy residual.
The two reference copper terms are before temperature correction. The hot
copper term already includes both. Never add a separate loop surrogate or
parent board loss to this total. Parent remote heat sets a boundary condition.

## Limits

A conditional point is a numerical solution. Check violations, shortfalls,
package limits, model sources and history. Treat missing points, possible
discontinuous conduction, thermal runaway and nonconvergence as unresolved.
A hot extrapolation beyond ratings is a failure signal. Never choose a layout
from the finite survivors of an incomplete sweep. Output is always unverified.

The estimate omits current limiting, saturation, core loss, capacitor ESR,
parallel bypass sharing, distributed AC effects, control and signal currents,
temperature-driven redistribution and enclosure details. Shared return width
can underestimate independent branch needs. Run the separate path, barrel,
assembly, EMI and complete-board screens. A changed device requires a new
footprint, parasitics, limits, loss data and refill. No production objective,
default optimizer decision or parent load is changed here.
