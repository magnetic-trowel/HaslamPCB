# Electrical and thermal interfaces between a host and its modules

The optional `interface` member of a qualified converter power deck describes
the **external host** at named module boundaries. The converter solver does
not infer source impedance, thermal contacts, or load admittance from the
pin names. Omit an unknown domain and record the missing evidence. Specify
at least one of `electrical`, `thermal` and `copper_dc`.

`haslam.stage.interfaces.evaluate(spec)` also accepts this object directly.
When a deck contains it, `host_models.measure` stores the result under
`proof.interface` in the member's `coupled.json`. The assurance record
reports it per member. The electrical and thermal matrices characterize the supplied boundary.
They do not re-extract it from a candidate or add a constant score to every
layout. Re-extract and update the deck when the external circuit, cooling,
port locations, bias or validated conditions change. The optional `copper_dc`
section below instead extracts the routed conductors at each verification pitch.

## Layout-dependent terminal resistance

Define each port with two ordered pairs of reference and pin numbers. The
first terminal of each pair injects the positive sample current into copper
and the second withdraws it. The return therefore runs from the receiving
device back toward the source. The two pairs must use distinct nets. Each
sample follows the named port order. Optional `max_V` limits apply to the
absolute drop of each port. No implicit limit is used.

This diagnostic example uses the up3 assembly, a 3 V supply, ideal 5 V
boost and constant load. The input and output capacitor lands define
the internal boundaries. Its DC terminal currents are mean values.

```json
{
  "schema": "haslam.host-interface/1",
  "source": "up3 ideal DC diagnostic with capacitor boundaries",
  "ports": ["in", "out"],
  "copper_dc": {
    "terminals": {
      "in":  {"feed": ["J1.1", "C1.1"], "return": ["C1.2", "J1.2"]},
      "out": {"feed": ["C2.1", "J2.1"], "return": ["J2.2", "C2.2"]}
    },
    "samples": [{"injection_A": [0.891761554519915, 0.535056932711949]}]
  }
}
```

The solver applies unit currents to each conductor on the refilled board,
reads all signed terminal differences, and checks energy, reciprocity and
passivity. It rejects open or ambiguous bindings. Shared metal produces
off-diagonal transfer resistance. Voltages follow from the complete
resistance matrix times the simultaneous port current vector. The
objective `converter.host_drop_V` is the worst absolute port drop in the
declared samples. Keep the signed results and per-net power in the evidence.
Never add the diagnostic DC loss to a switching solution that already
contains the same copper. The DC block excludes the converter interior,
terminal contact resistance, capacitance and frequency-dependent fields.
The supplied AC and thermal models remain separate calculations.

The two routed boards from [the spatial comparison](spatial-ablation.md)
gave these drops in mV.

| Sheet pitch (mm) | Control input | Control output | Spatial input | Spatial output |
| ---: | ---: | ---: | ---: | ---: |
| 0.32 | 2.684 | 17.678 | 10.218 | 7.027 |
| 0.24 | 2.686 | 17.737 | 10.230 | 7.068 |
| 0.18 | 2.690 | 17.778 | 10.251 | 7.111 |
| 0.14 | 2.691 | 17.801 | 10.255 | 7.135 |

The spatial alternative improved output delivery and worsened input
delivery. Its cycle loss was higher. Shared DC transfer between these two
particular port pairs was negligible. The analytic three-terminal test
also covers opposing currents on a shared branch. Independently assembling
one simultaneous excitation per net differed from the extracted matrix
by at most 3.53 × 10⁻¹³ V and 1.89 × 10⁻¹³ W across both layouts and four
pitches. This checks assembly on the same mesh. Finite-pitch error and
hardware accuracy remain separate questions.

Replay a member with `python tools/research/converter/verify_ports25.py MEMBER`.
The verifier reads the parent's `power-model.json` or an explicit `--deck`,
refills the output and compares direct voltage and power with the
pitch-specific receipts. The normal promotion path retains all measured
layouts in the archive. A declared interface violation at any evaluated
pitch excludes that candidate from delivery, and a candidate dominated
only by excluded layouts becomes eligible again.

## Example

This synthetic test network illustrates two loads drawing through a shared
10 mΩ feed and sharing a 2 K/W path to ambient. The limits and tolerances
are fixture inputs. No application values are supplied by default.

```json
{
  "schema": "haslam.host-interface/1",
  "source": "Analytic two-load test fixture",
  "ports": ["motor", "logic"],
  "electrical": {
    "band_Hz": 1000000,
    "R_ohm": [[0.04, 0.01], [0.01, 0.03]],
    "L_H": [[4e-9, 1e-9], [1e-9, 3e-9]],
    "tau_s": [2e-7, 5e-8, 1e-6],
    "g_sqrt_ohm": [[0.04, 0.02], [0.01, 0], [0, 0.02]],
    "samples": [
      {"frequency_Hz": 0, "injection_A": [2, 1], "max_V": [0.1, 0.1]},
      {"frequency_Hz": 200000,
       "injection_A": {"real": [1, 0], "imag": [0, 1]},
       "load_S": [[-0.1, 0], [0, 0.2]], "max_V": [0.1, 0.1]}
    ],
    "reduction": {"order": 1, "max_error_V": 0.001}
  },
  "thermal": {
    "band_Hz": 2,
    "G_W_K": [[1, 0, -1], [0, 2, -2], [-1, -2, 3.5]],
    "C_J_K": [[0.2, 0, 0], [0, 0.1, 0], [0, 0, 1]],
    "contacts": [[1, 0], [0, 1], [0, 0]],
    "samples": [
      {"frequency_Hz": 0, "heat_W": [2, 1], "max_rise_K": [9, 7]},
      {"frequency_Hz": 0.5, "heat_W": [1, 0], "max_rise_K": [1, 1]}
    ],
    "reduction": {"order": 1, "max_error_K": 1}
  }
}
```

The expected DC voltage drops are 0.09 V and 0.05 V. The temperature rises
are 8 K and 6.5 K. Use `python -m pytest haslam/tests/test_stage_interfaces.py`
for the independent AC branch-equation and nodal comparisons.

## Contract

- Give a nonempty source identifying the extraction and its operating conditions.
  Port names are unique. Their order fixes all sample vectors and matrix columns.
  Electrical voltages refer to each port's defined supply and return.
- All values use SI units. For AC use RMS phasors with the positive exponential
  convention. Drives and load matrices can be real arrays or equal-shaped
  `real` and `imag` arrays. Imaginary DC inputs are invalid.
- The host electrical model uses `haslam.physics.diffusion.Spectrum`. Supply
  reciprocal positive semidefinite port matrices R and L. Each positive
  relaxation time has one real row of (g) factors across ports. For a
  frequency-independent RL model explicitly supply two empty lists.
  With (s = j 2πf), the impedance is
  `Z = R + sL + gᵀ diag(sτ/(1+sτ)) g`.
  For the supplied current demand i, voltage drop v satisfies
  `(I + ZY)v = Zi`. Omitting `load_S` specifies current drive alone.
  Y can represent negative incremental impedance. The result flags active
  load behavior and gives the smallest singular value of I + ZY.
  Singular interactions are rejected. Passing individual samples cannot
  establish closed-loop stability, oscillation margin, or startup behavior.
- The thermal host requires reciprocal positive definite conductance G
  including paths to ambient, positive semidefinite heat capacity C, and
  a node-by-port matrix B of nonnegative contact fractions summing to one
  per port. Port temperature rise is `Bᵀ (G + sC)⁻¹ B heat_W`.
  A unit DC heat source at each port must produce a nonnegative rise at
  every contact. Specify nonnegative DC dissipation. AC heat describes perturbations
  about the operating point. Temperature rise excludes ambient and internal
  junction-to-port drops.
- Give a positive validated upper frequency for each supplied model.
  Requests outside 0 through `band_Hz` fail. Only listed operating samples
  are checked. The result makes no continuous-frequency guarantee.
- Optional limits are per-port magnitudes at that specific sample.
  `limits_ok` is false on any measured breach, true when every supplied
  sample has a passing limit, and null when limits are incomplete and no
  breach is known. `complete` describes evaluation coverage. A valid result
  can still report an exceeded limit.
- Optional reduction requires a positive integer order and explicit absolute
  error tolerance. The full port response is evaluated at every requested
  drive. A smaller passive projection is qualified only if each complex
  response agrees within tolerance and every port's limit decision agrees.
  Otherwise `used` stays `full`. This verification adds work and makes no
  claim of acceleration for a one-off characterization.

## M19n.25 interacting supplies on a synthetic host

Run `PYTHONPATH=haslam/src python tools/research/converter/host_interactions25.py --save-interface /tmp/three-ports.json` under the HaslamPCB Python environment. The JSON is the `interface` object alone. It can be attached to a compatible power deck after verifying port order, operating assumptions and return paths. The benchmark does not bind this synthetic network to a real layout.

Three converters share a 12 V source. A 6 × 4 node mesh with 10 mm spacing represents each conductor layer. The feed uses 1.5 and 3 mm branches. The return uses 8 mm branches with two edges missing at a slot. Both have 35 µm copper and finite source connections. Each port measures the difference between a supply contact and its own return contact. The fixture specifies branch inductances, contact footprints, regulator bandwidths, capacitors, thermal links and heat capacities. These values exercise the interface and carry no component qualification.

| Fixture input | 5 V buck | 3.3 V buck | 24 V boost |
| --- | ---: | ---: | ---: |
| Input power (W) | 11 | 7 | 14 |
| Dissipated power (W) | 1 | 0.9 | 1.3 |
| Capacitor (µF) | 22 | 47 | 10 |
| Series resistance (mΩ) | 5 | 8 | 12 |
| Series inductance (nH) | 1.1 | 1.5 | 2 |
| Load pole (kHz) | 25 | 60 | 12 |
| AC perturbation (A RMS) | 0.18 | 0.13 | 0.27 |

DC uses fixed demands at nominal bias. At AC the load combines a negative incremental conductance with a single pole, `−(P/12²)/(1+s/ω)`, and the local series RLC capacitor admittance. The fixture sweeps 44 frequencies from 10 Hz to 2 MHz. It exercises both coincident drives and 120° staggering at each frequency. Thermal tests apply DC and 25 harmonic perturbations through pairs of weighted contact patches. Every node has a path to air, with two additional chassis contacts.

The host adapter receives port matrices derived by magnetic diffusion reduction. The **independent electrical check** stamps all 48 conductor nodes and three internal capacitor nodes directly from the RL branches and converter admittances. It never uses the reduced impedance. The thermal check retains all 24 temperatures and 62 edge heat flows in one simultaneous solve. Both checks use the same fixture definitions. They test the mathematical interface and reduction, including signs and units, without validating the physical parameters against hardware.

| DC result | 5 V buck | 3.3 V buck | 24 V boost |
| --- | ---: | ---: | ---: |
| Supply drop with all drives (mV) | 54.95 | 55.20 | 54.49 |
| Supply drop with own drive only (mV) | 20.14 | 12.89 | 24.82 |
| Contact rise with all drives (K) | 44.71 | 44.58 | 42.19 |
| Contact rise with own drive only (K) | 23.82 | 18.72 | 25.35 |

The maximum complex-response differences from the full solves were below 5 × 10⁻¹⁶ V and 1 × 10⁻¹³ K. The further electrical projection from 28 to 9 states stayed within 1 µV on all 89 drives. The thermal projection from 24 to 12 states had a maximum error of 0.00116 K against a 0.01 K numerical tolerance. Reducing to three thermal states raised the peak error to 0.337 K, so the adapter correctly kept the full thermal response.

**Phase is a trade-off.** At 400 kHz, staggering reduced the first port's perturbation magnitude from 5.81 to 1.45 mV and increased the third port's from 5.21 to 7.74 mV. The test shows why one scalar ripple score cannot protect all ports. No physical limits were specified, so `limits_ok` remains unknown. Neither phase locking, nonlinear regulation, coupled temperature feedback, stability, nor continuous-frequency behavior is established by these samples.

Run `python -m pytest haslam/tests/test_stage_host_interactions25.py haslam/tests/test_stage_interfaces.py` for the regressions. Reversing one port in the supplied matrices preserves passivity and still passes the ordinary input checks. The independent nodal comparison detects the polarity error.
