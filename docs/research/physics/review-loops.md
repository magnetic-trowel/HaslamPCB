# Review switching, bypass and receiver loops

Use the schematic to choose a closed path for the **change in current**
between two switch states. For a synchronous buck, trace the commutation
through the input capacitor and the two switches. A steady current shared
by both states cancels. For a bypass capacitor, follow the supply to the
load and the return to the capacitor. Give the tool the ordered copper
legs as [net, injection pad, withdrawal pad]. The idealized device link
runs from each withdrawal pad center to the next injection pad center,
including the link from the last leg to the first. Check every link
against the package and circuit. A missing copper trace cannot be replaced
by a guessed device link.

Example checks file for a two-terminal supply path and a feedback receiver
with a shared return, using illustrative instantaneous conditions

```json
{
  "loops": {
    "input-to-feedback": {
      "drive": [["VIN", "C1.1", "U1.1"], ["GND", "U1.2", "C1.2"]],
      "receiver": [["FB", "R1.1", "U1.3"], ["GND", "U1.2", "R1.2"]],
      "di_dt_A_per_s": 1000000,
      "current_A": 0.5
    }
  }
}
```

Give each configuration a distinct ID. Omit the receiver and excitations
for loop geometry and copper resistance alone. With a receiver but no
excitation, the result gives signed transfer coefficients. Each scalar
excitation is optional. No edge rate is inferred from switching frequency.

* Unit-current sheet solves include vias, current splitting and conditional
  saved fills. Each net can occur once per path. Single-layer terminal
  contacts are required. Through-hole package entry, repeated legs on
  one net and multiple independently driven phases require a richer
  current model. A numerical closure residual above 0.0001 mm for unit
  excitation invalidates the result.
* The area vector is half the integral of position crossed with current
  element divided by current in board coordinates, with depth positive
  toward the back. The norm includes cancellation. It describes the
  magnetic dipole and does not bound local pickup. Resistance excludes
  components. A large assumed closure can dominate a small copper edit.
* The adjoint receiver uses the same sheet model. Shared resistance is
  the sum of its oriented pad voltage drops under unit source drive.
  The regularized Neumann kernel from the main susceptibility solver
  yields signed mutual inductance. Magnetic voltage is the oriented
  inductive drop M dI/dt, shared voltage is R I. Inspect both polarities.
  Neither predicts loaded receiver voltage or stability by itself.
* Patch width equals requested pitch and smoothing radius is 0.45 times
  pitch. Requests over 100 million patch pairs give an error. Use
  `--refine` to repeat with both lengths halved. Check changes in magnitude,
  sign and node counts. The mesh can hit a geometry-dependent size limit.
  Coincident or nearly coincident paths, shared conductors, cancellation
  and uncertain closures can be extremely sensitive to regularization.
  Never claim convergence from unchanged node counts or a single sign.
* The current distribution is DC. Skin and proximity effects, dynamic
  return redistribution, other unexcited conductor responses, capacitive
  coupling, package internals, loop gain and receiver filtering are outside
  this screen. Compare candidate layouts under the same explicit assumptions
  and confirm decisive cases with frequency-dependent extraction.
