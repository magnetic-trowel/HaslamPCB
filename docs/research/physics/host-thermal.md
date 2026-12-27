# Static thermal coupling at host pads

Use `thermal_dc` in a [host interface](host-interfaces.md) to ask
how much a specified combination of heat sources raises each contact
above ambient. This is a linear, steady-state board calculation.
The caller supplies the heat actually entering the board at each port.
Package resistance, air cooling of the package and internally generated
copper losses would require separate inputs or models.

## Example

The following is a sensitivity experiment for the rail28 host. The two
1 mW injections and material and convection values are explicit scenario
inputs. They have no status as measured board properties or design limits.

```json
{
  "schema": "haslam.host-interface/1",
  "source": "rail28 contact sensitivity experiment",
  "ports": ["ic", "inductor"],
  "thermal_dc": {
    "contacts": {
      "ic": {"U301.1": 1},
      "inductor": {"L301.1": 0.5, "L301.2": 0.5}
    },
    "h_W_m2K": 20,
    "k_cu_W_mK": 390,
    "k_in_W_mK": 0.5,
    "k_z_W_mK": 0.3,
    "plating_mm": 0.02,
    "samples": [{"heat_W": [0.001, 0.001]}]
  }
}
```

* Bind every named port to physical pad tokens. Each weight is positive
  and the weights sum to one within each port. A pad sharing its token
  with another physical pad is ambiguous. Missing or unresolved contact
  copper fails extraction.
* Supply positive copper, in-plane laminate and through-plane laminate
  conductivities, and a positive effective ambient heat-transfer
  coefficient applied on each face. Barrel wall thickness in mm is
  required when vias or plated through pads are present. The board
  supplies the dielectric gaps and copper thicknesses. A fallback
  stackup requires explicit `"allow_default_stackup": true`.
* Supply at least one nonnegative vector of powers in port order. An
  optional `max_rise_K` vector in a sample requests a per-contact
  comparison. Without it, `within_limits` is absent. `peak(receipt)`
  reports the largest contact rise over all samples. Junction and
  whole-board hotspot temperatures are outside this result's scope.

## Extraction and verification

`host_thermal.assemble(model, ports, board, fills, pitch)` returns
`(thermal, B)`. The sparse conductance matrix is `thermal.A`. Its cell
indices follow `thermal.idx`, with inactive substrate marked −1. Each
column of B distributes 1 W according to the named pad weights and the
covered cell area of each pad. Sensing uses those same weights. With
`A X = B`, the transfer in K/W is `B.T @ X`. The implementation checks
the nodal residual, ambient heat balance, reciprocity and passivity.
An independent direct solve for any sample uses
`B.T @ spsolve(thermal.A, B @ heat_W)`.

The EM board mesh uses the actual outline origin, copper layers, traces,
pad geometry, refilled polygons and barrel positions. The existing thermal
network includes horizontal sheet conduction, through-stack laminate,
barrels and ambient conductance on both faces. Narrow bar conductances
use the EM mesh's width and length correction. Neighbouring raster
cells on different nets couple laterally through laminate. Fine gaps
on the same net, partial pad coverage, thermal reliefs and clipping at
outline edges remain pitch dependent. Barrel links approximate drilled
pads using the drill diameter and cell location. Refining the pitch can
change which geometric details the raster resolves.

| Pitch mm | Incumbent peak K | p1 peak K |
| ---: | ---: | ---: |
| 0.32 | 0.25908 | 0.20274 |
| 0.24 | 0.26082 | 0.19927 |
| 0.18 | 0.24299 | 0.19146 |
| 0.14 | 0.25013 | 0.19369 |

Both boards came from the completed rail28 run. At 0.24 mm the two
off-diagonal couplings were 61.296 and 50.406 K/W respectively. A
separate sparse solve of the combined load agreed with the unit-response
prediction to within 2 × 10⁻¹³ K. The maximum ambient balance residual
across all unit excitations and pitches was below 7 × 10⁻¹² W. The
direction of the difference held at each pitch. Individual estimates
varied nonmonotonically, so the linear solver check alone cannot
establish physical convergence.

Run `pytest haslam/tests/test_stage_host_thermal.py` for the exact
two-node coupon, translated contact geometry, refill and barrel changes,
input validation and independent dense solve.

For an exported board and its `power-model.json`, run
`python tools/research/converter/verify_thermal25.py BOARD DECK`
with the HaslamPCB source on PYTHONPATH. The checker uses independent
simultaneous drives and sparse factorization on the same conductance
assembly. It prints board digest, input conditions, response differences
and energy balance at each pitch. With the prescribed two-contact test,
the production host model also recorded 0.26082 and 0.19927 K as
`converter.host_rise_K` on the two refilled layouts at 0.24 mm.
These are contact rises under supplied heat loads. They exclude internal
package temperature gradients and electrical feedback from heating.
