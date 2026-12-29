# Signed harmonic screens on released switching layouts

These are development measurements. The ten pairs cover five released switching schematics with two starts each. Each pair compares the R9 selection and its archived retry. The reference uses two independent PEEC grids and the original saved, refilled copper. The reviewer solves the terminal currents again. The comparisons use the nominal declared pulse on each schematic.

## What the signals mean

The static screen uses the closed DC current moment. The harmonic readout projects both net displacement and signed area onto the existing loss-orthonormal modes. At a sheet contact it closes the normal flux at each edge midpoint to the electrical contact centroid. For a barrel it includes the two short connections from metal to the ideal electrode. DC closure already contains the full ordered package path. Without these links a change of coordinate origin can create a false moment.

The signed vector at frequency f is half the integral of position cross current density for a unit phasor drive. RMS dipole magnitude multiplies the complex vector norm by the RMS current at each frequency, with the finite rise and fall times included. The reviewer uses board x, y and depth toward B.Cu. The full solver's z convention is opposite. Comparing axial vectors requires reversing x and y signs while retaining z.

The field sensitivity in V/T is the angular frequency times the area norm in m². It assumes a uniform incident field and serves as an orientation-independent scale. A real victim needs its own return, connection and impedance. No magnetic receiver was inferred on these layouts. The electric screen uses signed Maxwell coupling to a declared fixed-potential net, reporting current magnitudes from the voltage derivative. A tracking case moves only the specified follower conductors. Higher harmonics, including even orders, may matter. The three samples cannot certify emissions.

## Accuracy and directional checks

At the 0.5 mm conductor pitch, errors below are medians across 20 designs. Magnitude is relative to the median full-solver norm and vector error uses the mean complex reference vector. Pair counts use the ordering of the two reference medians. Some higher-harmonic reference intervals overlap.

| Harmonic | DC magnitude error | AC magnitude error | AC complex vector error | DC directions | AC directions |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 77.66% | 3.65% | 6.24% | 7/10 | 8/10 |
| 3 | 83.98% | 4.83% | 6.46% | 6/10 | 9/10 |
| 5 | 84.29% | 4.80% | 6.66% | 6/10 | 9/10 |

The largest carrier vector error was 24.57%. With a 0.25 mm conductor pitch the median magnitude error fell to 3.50% but maximum vector error rose to 31.79%. The field patch budget can limit convergence even as the conductor mesh gets finer. A scratch experiment reprojecting the same modes on up to 3,456 field patches reduced the largest carrier vector error to 17.54% and got nine carrier directions right. It raised median field time and did not eliminate the carrier reversal. Production retains the economical field solve.

The nominal source excites the sheet from ideal electrodes. A second model includes the magnetic driving field of straight package links and radial pad flows. Comparing the same driver on both layouts and requiring direction to agree for both drivers at both 0.5 and 0.25 mm yielded seven agreeing pairs per frequency. All seven matched the reference median order at each harmonic. At 3f and 5f one of those seven had overlapping independent reference intervals. The remaining three pairs per frequency need more information. Driver agreement is a sensitivity test and cannot guarantee correctness.

For the fixed-potential electric screen the 20 victim observations had median relative errors of 26.36% and 6.04% on the first and refined panel meshes. The refined results ordered all ten pairs correctly, including all eight with separated reference bounds. Tracking was available on only four observations. Both pairs ordered correctly with 4.1% median error. The electric benchmark measures the mutual capacitance contribution through peak injection. A separate time-domain test checks the finite-ramp RMS spectrum.

In one single-thread replay the additional modal projection and readout routines took a median 6.3 ms at 0.5 mm. The full loop evaluation took about 0.58 s in that run. The readout timing excludes preparing edge-contact indices. Shared-machine timings are indicative.

## Reproduce the comparison

Supply the installed reviewer or the repository Python environment. Use the paths to sealed referee outputs and the exact approved fixture folders. The fixture map names every board to include. A second run entry can use another receipt root. Use one entry per board and seed combination.

```json
{
  "arms": ["r9", "retry"],
  "pitches_mm": [0.5, 0.25],
  "runs": [{
    "receipts": "/path/to/released/referee-output",
    "fixtures": {"board-label": "/path/to/immutable/fixture"}
  }]
}
```

```sh
python tools/review/campaign/r10/copper/spectral_replay.py plan.json results.json
```

The output must be a new file. The helper checks manifest binding, fixture hashes, native board and sidecar identity. It reads existing signed reference signals without launching KiCad or recalculating the referee. A missing waveform, unverified closure, unpaired candidate or unresolved reference interrupts the diagnostic rather than reducing the denominator.
