# Return copper for a switching cell

Opt-in proposals in haslam.stage.copper_shield. No default router changes.
Use beside the existing Stage 08 sheet and contact checks, with the
unchanged layout and a conventional pour as controls.

## Experiment

From the Stage kit environment with KiCad and a fresh destination, run

```sh
python tools/research/elastic/stage_shield_bench.py trial --gap 0.2 --offset 1.5
python -m pytest -q haslam/tests/test_stage_copper_shield.py
```

The fixture has a switch trace, an adjacent quiet trace, a detoured return
and ideal end connections. Gap is dielectric thickness in mm. Offset is
centre spacing in mm. The manually specified two-layer model uses 35 µm
copper, relative permittivity 4.2, 500 kHz and 30 MHz. The quiet trace is
held at zero potential during the switch excitation for electrostatics.
It carries no externally imposed current in the magnetic solve. The model
does not infer these conditions from the project's fabrication data.
The benchmark reports actual refilled additions in square mm. Uniform
targets the proposal area at price one before refill. Check achieved
areas. Reject unmatched controls when claiming equal area.

## Integration

Use operating facts including verified current and frequency. Pass the
facts dictionary from a compiled intent file to adjoint.window. Confirm
w.op_point, w.f_fund and w.f_edge against the intended cell before use.
Select a physical return net, an observed quiet net and a legal design
window. Reserve protected exits, via sites and assembly clearances.

```python
from haslam.stage import adjoint, copper_shield as cs

w = adjoint.window(path, cell=cell, intent=facts, pitch=pitch)
r = cs.ground_room(board, fills, return_net, layer, room=room,
                   protected=protected, minimum=minimum, guard_mm=guard)
fields = cs.coupling(w, quiet_net)
shape = cs.shield(w, fields, r, price=required_ratio)
zones = r.zones(shape)
# Independently on a layer facing the switching current
alternative = r.zones(cs.image_front(w, r, fraction=peak_fraction))
```

Both choices grow ordinary additive zones from connected copper. Write
each separately on the original using critical_write.append_items and
preserve the project rules. Treat missing support, open circuits, stale
fields, unresolved solves or invalid geometry as rejected proposals.
Refill and rebuild the complete current and contact basis after each edit.
Audit lost copper on every net and layer, slivers, native DRC, integrity,
assembly, exits and all load and thermal limits. Ground available to a
polygon can still be a poor RF return. An isolated island is unacceptable.

## Why two generators

The first uses the layered electrostatic operator. Let u and v be the
potentials at an empty panel with the switch and quiet net respectively
excited at 1 V. Adding one grounded panel changes the Maxwell matrix by
an outer product divided by the positive Schur complement S. The switch
diagonal grows by u²/S. The off-diagonal moves towards zero by uv/S.
The selection inequality uv > price × u² cancels S. The individual field
maps approximate S with the self coefficient. The ratio is exact only
for one panel in this discretization. Buffered groups interact. Neither
the price nor the field predicts an achieved finite change.

The second uses the complex edge-band switch current. Project each
in-plane component towards an ideal parallel plane by convolving with
h/(2π(r²+h²)^(3/2)), integrated over the receiving pixel. Add complex
contributions before squaring. The fraction selects a contour of this
squared magnitude. It is a proposal parameter, never a copper area rule.
The ideal image omits real slots, screening by intervening layers,
vertical current and finite return impedance. Recompute with the actual
magnetically coupled conductor network and lumped components.

## Comparison and scope

For every legal refill rebuild adjoint.window and call measure(w,quiet_net)
at each actual pitch and window. Check w.m.check() and investigate warnings.
Use the same loaded drive at each frequency. Keep source, stack, circuit,
terminal identities and pose fixed within each comparison. frontier accepts
a mapping from proposal ID to ordered lists of those records. It checks
matching excitation contracts and requires at least two different contracts.
Callers must actually refine and confirm resolution. Changing a drive alone
does not test discretization. Use separate comparisons for released poses.

The five smaller-is-better diagnostics are copper R at the fundamental,
stored magnetic energy expressed as L at the edge, copper R at the edge,
switch Maxwell self-capacitance and magnitude of mutual capacitance.
A candidate is dropped only if another clears the observed paired spread
in every changed diagnostic without a regression. Retain ties. Spread
is empirical. A shortlist never establishes qualification.

The R terms are alternative frequency samples per unit excitation. Do not
sum them as losses. Stored inductance is not a prediction of dissipated
energy. Mutual capacitance times voltage slew estimates displacement
current into a clamped net. Convert it to voltage only with the actual
termination and return impedance. Maxwell loading is separate from the
lumped capacitors in the frequency solves. No transient, EMI compliance,
package rating or measured material properties are implied.

## Signed matrix handoff for supply dynamics

Use port_rl for a different experiment from measure. Build a fresh
haslam.em.kicad.BoardMesh over the full current path with actual fills,
both rail and return, and any relevant coupled copper. Install the
terminals with bm.pad before adding any circuit parts. Reject topology
warnings and check that narrow traces have resolved on two actual grids.
A through pad is equipotential on the represented faces. This assumption
does not replace the finite-contact solver. Preserve the underlying
ordered physical pad UUIDs and faces outside the mesh.

```python
for drive in ordered_drives:
    for token in drive:
        bm.pad(token)
R, L = cs.port_rl(bm.m, ordered_drives, frequency_Hz=f)
```

Each drive is a real dictionary of signed terminal currents per unit
coefficient. Include the return explicitly, balancing each connected
piece. For a two-terminal source feeding a load, inject +1 at its positive
pad and −1 at the load input, then +1 at the load return and −1 at the
source return. Repeat in the same order for local capacitors. For a cycle
basis include the winding pattern first as required by that model.

The columns of currents yield Z by terminal work. Independently check
the complete complex power matrix I* (Rbranch + jωLpartial) I, transpose
reciprocity and passivity. Return Re Z in ohms and Im Z / ω in henries
with signed off-diagonal entries. No circuit parts, inferred package,
thin-track lumped shortcut, dielectric displacement or parallel pin
contact model is included. Finite filaments resolve some current crowding.
Test thickness subdivisions, window and frequency. Changing drive order
or polarity requires the same transformation of every attached matrix.

For the Stage 12 voltage diagnostic, use a frozen frequency only as a
sensitivity case. Replace the old vertical-only copper L entirely. Add
separately evidenced external L exactly once. Do not add port R to
existing sheet R. A combined R is adequate for a voltage-only replay,
but it gives no independent sheet heat allocation. Keep the validated
thermal solver separate. A single-frequency extraction cannot establish
a broadband impedance peak, an edge waveform or a hardware rating.
