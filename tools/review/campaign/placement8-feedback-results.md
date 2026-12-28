# Starting widths and feedback pickup

On **seven fresh routed boards**, widening declared current paths from the start cut median paired probe loss by 56% and worst drop by 62%. All seven passed native checks. One board developed much stronger coupling to feedback. A reviewer should show the displaced return and request a receiver check before favoring such a route.

## Starting widths

This follow-up to the [placement replay](placement8-results.md) used every ordinary field case at seed 347, one per circuit. Each reroute started from the exact joint placement, project, seed, 95-second allowance and backend of the fresh crossover. The width proposal changed only soft planner targets. Existing rules, exclusions and retry policy still applied. The last loss column uses the reviewer’s public choice on the **original joint** board.

| Circuit | Requested widths, mm | Drawn widths, mm | Joint mW | Wider mW | Reviewed joint mW | Joint → wider worst mV |
|---|---|---|---:|---:|---:|---:|
| analog1 | 0.60 | 0.60 + 0.20 | 0.00240 | 0.00105 | 0.000267 | 0.219 → 0.084 |
| buck5 | 0.274 / 1.70 | 0.274 / 1.70 + 0.20 | 7.609 | 4.316 | 2.959 | 9.238 → 3.754 |
| buck6 | 0.15 / 0.60 | 0.20 / 0.60 + 0.20 | 37.012 | 22.512 | 17.630 | 23.278 → 10.564 |
| down1 | 0.60 / 1.20 | 0.60 / 1.20 | 51.657 | 42.056 | 7.534 | 22.577 → 19.159 |
| linear | 1.905 / 1.905 | 1.905 / 1.905 | 5.091 | 0.581 | 0.171 | 10.590 → 1.164 |
| up3 | 1.257 / 0.503 | 1.257 + 0.20 / 0.503 | 5.915 | 2.228 | 0.819 | 7.818 → 1.835 |
| usb1 | 0.65 | 0.65 | 0.01835 | 0.00752 | 0.00598 | 0.836 → 0.293 |

The slash separates input and output. A plus joins different widths on one rail. Seven legs widened along the whole track, four only in part and one kept the higher class floor. For buck5 the 1.70 mm output spanned 39.51 mm plus 0.85 mm at 0.20 mm. Median reported routing times were 41.46 s and 28.53 s. The rerun had lighter machine load. Independent native, DC and field checks took another 50.94 s median.

For uniform thickness and fixed track lengths, minimizing Σ L I²/w at fixed Σ L w gives width proportional to current. We scaled the declared positive current per net until one target reached its narrowest loaded land. This is one possible area allocation. Branch currents, actual lengths and available space can differ. Existing pours and compact nodes got no width request. A protected route would preclude this reset experiment. The backend generated its ordinary retry settings when wider classes activated them. The initial settings audit paused on that difference. We kept the first analog route, regenerated and verified every setting from the plan and retained the router times. First-attempt process telemetry is missing for analog1.

Values use the 0.25 mm DC sample. All seven improvements over bare joint held across disjoint 0.50 and 0.25 mm sample ranges. Reviewed joint had lower loss on all seven and lower drop on six. On buck5 its drop was 4.122 mV. In the separate field solve, wider starts reduced modeled copper loss on all six eligible pairs and reduced switch-node loss against reviewed joint on all three eligible pairs. Buck6 lacked complete U7 drive. Peak pickup rose on analog1 and buck5, overlapped on down1 and up3 and was unavailable on three boards.

## Why feedback needs its own witness

On buck5/347 the switch copper and VSENSE conductors stayed identical. A +24 V branch to J3 moved underneath VSENSE on the other layer. The new facing area was **0.327 mm²**. Ground facing fell from 1.818 to 1.037 mm², or 100% to 57% of the observed VSENSE area. Same-layer spacing to drive copper increased from 1.283 to 4.311 mm and projected parallel track length fell from 2.525 mm to zero. Those two screens missed the problem.

The installed 0.5.10 reviewer used the original bypass drive, with two oriented passive receiver paths. The lower path runs from U1.4 to R2.1 and returns from R2.2 to U1.6. The upper path runs from U1.4 to R1.2, R1.1 to C3.2 and C3.1 to U1.6. Each component closes its own path. The test requires no assumed switching slope. The full solver reports peak magnitude, so it cannot validate polarity.

| buck5/347 | Lower mutual pH | Upper mutual pH | Ideal divider pH | Independent pickup mV |
|---|---:|---:|---:|---:|
| Joint | −49.9 / −63.4 | 53.5 / 47.2 | −11.5 / −22.3 | 2.96 / 1.06 |
| Wider start | −369.2 / −380.7 | 40.1 / 39.0 | −217.4 / −224.9 | 38.80 / 36.71 |
| Public choice | −49.9 / −62.5 | 20.2 / 9.4 | −23.9 / −35.8 | 3.08 / 7.95 |
| Other proposal | −49.4 / −63.2 | 54.4 / 47.6 | −10.9 / −22.1 | 2.65 / 1.48 |

Magnetic pairs use 0.60 and 0.30 mm after four of ten layouts exceeded the 0.25 mm pair budget on at least one arm. The original joint and wider pair also agreed at 0.50 and 0.25 mm. On those meshes lower ground resistance rose from 3.04–3.06 to 7.63–7.67 mΩ and shared resistance flipped from +0.051…+0.075 to −43.44…−43.23 µΩ even as computed receiver area shrank. Facing and return changes coincided. Their individual contributions remain unresolved.

Independent pickup uses 0.42 and 0.32 mm. The ideal divider weights lower and upper signed mutual by 10/15.9 and 5.9/15.9, assuming an AC short through C3 and negligible input loading. It captures the direction on 347. On 211 the pickup ranges overlap. On 569 the public choice increased pickup despite the smaller ideal magnitude and the upper arm reversed sign between meshes. Preserve that uncertainty.

## How often a geometry warning helps

The panel had 127 distinct alternative files compared with 21 joint parents on seven circuits. Of 64 eligible pickup comparisons, only 13 parents on five circuits contributed. Lower and higher require disjoint ranges. The other 63 comparisons lacked matching support. Counts below overlap.

| Change at any named victim | Higher | Lower | Overlap |
|---|---:|---:|---:|
| All eligible | 17 | 18 | 29 |
| Newly facing a drive net | 3 | 2 | 0 |
| Newly facing any non-reference net | 5 | 2 | 2 |
| Reduced reference coverage | 5 | 3 | 2 |
| Smaller same-layer gap | 7 | 10 | 7 |
| More projected parallel length | 10 | 3 | 7 |

Use the changed neighbor as a diagnostic. The two public-choice regressions escaped every listed geometry warning. Projection counts parallel straight-segment overlap regardless of separation. The analysis uses observer identities from the benchmark, the last drive leg as reference and the bypass supply when the analog observer omits a source net. A real client should declare these roles.

Follow [the pilot](placement8_width.py), [paired checks](placement8_width_pair.py) and [receiver audit](placement8_feedback.py) with the saved crossover and [fresh review](fresh_finish8.py) archives. Inspect `summary.json`, `paired.json`, `screen.json`, `views.json`, `receivers.json` and individual CLI reports. These exploratory comparisons provide no hardware calibration.
