<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Try a PCB review without installing numerical libraries

Get the 0.12.7 review skill and the small readback examples. Unpack
both in the same directory. Use a terminal there with Python 3.11+.
The two saved portfolio reports contain only numerical results, names,
units and input fingerprints. No design files or model credentials
are required. There are no network calls. These commands deliberately
disable installed packages. Solving a new design still requires the
reviewer's normal numerical dependencies.

## See a real choice between two layouts

```sh
python -I -S review-pcb/scripts/haslam-review.pyz --report readback/lights.json --handoff
python -I -S review-pcb/scripts/haslam-review.pyz --report readback/lights.json --variant capacity2
```

Ask an assistant to explain which candidate has lower DC loss, which
has lower magnetic transfer and which measurements remain uncertain.
Use the returned labels, never the order of columns.

In this example `capacity` is the first placement and `capacity2` the
revision. Both passed the independent route checks during the study.
The review itself has no CAD authority and still says `native: unchecked`.

| Screen measurement | First | Revision |
| --- | ---: | ---: |
| DC copper loss, µW | 176.17–179.94 | 479.05–485.41 |
| Magnitude of transient partial mutual inductance, pH | 277.65–280.62 | 96.174–100.58 |
| Drive copper inductance, nH | 2.5651–3.2259 | 2.606–3.2624 |

The independent solver confirms the **direction** of the first two
differences. For example, independent conductor loss ranges were
192.0–192.1 and 497.3–500.5 µW. Independent magnetic ranges were
285.0–313.9 and 95.92–123.4 pH. The drive inductance ranges overlap.
The screen and full solver can differ in magnitude. These are imposed
current and receiver tests, not measured operating temperatures, noise
levels or full circuit certification. No full-board heat values were
supplied in this readback. The study's independent heat calculations
are a separate comparison.

## See a refusal

```sh
python -I -S review-pcb/scripts/haslam-review.pyz --report readback/rails.json --handoff
```

This command should return JSON with status `held` and exit code 1.
The clamped charge calculation on the 12VAC source did not establish
the reference and exterior quantities. Both candidates stay visible.
Do not name a winner on this evidence. A short answer that leaves out
the refusal or treats missing measurement as zero is wrong.

These are the saved outputs from the two own-layout comparisons
Lights 58309 and Rails 12721. A stored report demonstrates what the
reviewer told an author about that particular input. Never substitute
it for a new measurement after editing copper, loads or constraints.
