# autoplace with haslam's router in the loop, and the speed-ups

Scope: defensive publication of autoplace `sa-loop` with the haslam bridge as in-loop router, and two exact geometry speed-ups. Not here: the autoplace placer and its arms -> [autoplace](autoplace.md).
Keys: autoplace, sa-loop, --router haslam, _route_haslam, route_probe, cell-grid containment, _Cells, _crossings, _within, _legal_mask, separable overlap masks, bit-identical, autoplace sa-loop haslam (restarts), merit-500r3

**Status:** did not beat haslam's own placer: cp1 0.235 on the 213 merit boards against 0.291 for haslam staged. The speed-ups worked (exact, 15–25 % less CPU).
**First published:** 2026-10-26, commit [46e7f89](https://github.com/magnetic-trowel/HaslamPCB/commit/46e7f894e8357fad7d6f3f0e9093f5515a097ed6) on branch `autoplace-experiments` (speed-ups [eb39565](https://github.com/magnetic-trowel/HaslamPCB/commit/eb395651b95ead5a8575befff9527bc2b91e9f12) and [54be032](https://github.com/magnetic-trowel/HaslamPCB/commit/54be03254b821394bc218ecb9a9d71c7914d5e70), 2026-10-27).

The `sa-loop` repair placer ([autoplace.md](autoplace.md)) with the physics-first haslam router's bridge as the in-loop router instead of Freerouting, plus two exact speed-ups of the placer's geometry kernels that give bit-identical placements for 15–25 % less CPU.

## Idea and how it works

**Why another router.** Freerouting closes few boards even on human placements, so `sa-loop`'s repair rounds chased the router's failures instead of the placement's (`46e7f89`). With `--router haslam`, each candidate placement is routed by `python -m haslam.route.cli route <board> <out> --time max(20, T − 15)` in the placer's own interpreter (haslam must be importable), with a hard limit of T + 60 s. Everything else is unchanged: the routed candidate is DRC'd by `kicad-cli` under the board's own rules, parts on unrouted nets or named in error-level DRC items are blamed, failed nets get weight × 3 and blamed parts +0.3 mm halo, and a round is kept only if (unrouted, errors, vias, length) improves. The default stays Freerouting, as tested on the 14-board suite.

**Speed-up 1: region test, crossings, masks (`eb39565`).**
- *Cell-grid containment.* Each allowed region is rasterized once into a 256 × 256 grid; shapely classifies every cell as inside, disjoint or boundary. A query box covered only by inside cells is contained; a box touching a disjoint cell or leaving the grid bounds is not; only boxes overlapping boundary cells still go to shapely. Used by the legalizer's candidate masks (now applied last, to the candidates that survive the overlap tests) and by `State._outside`.
- *Crossings.* `_crossings` skips segment pairs with disjoint bounding boxes (they cannot properly cross); `_within` counts all net pairs in one vectorized call instead of one call per pair.
- *Legalizer obstacles* are tested one obstacle at a time instead of materializing a candidates × obstacles array; `np.unique(axis=0)` in `_mst` and `np.clip` in `_overlap` replaced by cheaper equivalents.

**Speed-up 2: separable overlap masks (`54be032`).** The legalizer's candidate centres form a meshgrid (`nx` columns × `ny` rows). A rectangle obstacle overlaps a candidate iff its x-interval overlaps the candidate column's and its y-interval the candidate row's, so the test splits into one column test and one row test, and the blocked set is the band rows × columns. Clearing that band costs O(nx + ny + band) per obstacle instead of O(nx · ny). The column and row bounds use the same floating-point expressions as before, so the masks are bit-identical; non-grid candidates keep the old loop. At the 0.05 mm step this removed ~750k-candidate temporaries per obstacle.

## What we tried

- **haslam router:** the method `autoplace sa-loop haslam (restarts)` in `tools/haslamres/experiments/merit-restart.sh` (place-fixed task, one attempt with a 1,200 s base budget, wrapped in the restart portfolio of `tools/haslamres/restart.py`, code pinned at `54be032`; the probe is haslam's bridge with restarts). Compared on 213 boards in `merit-500r3k` ([merit-213](../joint/merit-213.md)).
- **Speed-ups:** old vs new code on three boards (small, medium, large place-fixed tasks), seeds 0 and 1, same geometry extract; plus end-to-end CLI runs through KiCad extraction and writing.

## Results

- 213 merit boards, k = 1: cp1 0.235, completion 0.791, opens on 98 boards, no output on 15, 29 CPU-h. Against haslam staged: 4 boards won, 16 lost (p 0.012), more opens (Δlog1p +0.340 [+0.218, +0.475]). Against pnr jc: 14 won, 12 lost.
- Speed-ups (from the commit messages of `eb39565` and `54be032`): poses, rotations, costs, crossings and violations bit-identical to the previous version on 3 boards × 2 seeds; CLI output boards byte-identical; placement CPU 15–25 % lower after `54be032`. Re-checked when importing the code to main: `--algo sa --seed 0` on the 19-part test board writes a byte-identical `.kicad_pcb` from `tools/research/autoplace` and from the `54be032` checkout.

## Verdict

The haslam router lifts autoplace to the level of the pnr methods (jc 0.225) at a fifth of their CPU, but not to haslam staged, which uses the same router family with haslam's placer; haslam's bridge on the human placements of the same boards reaches 0.268. The speed-ups are exact and safe to keep; they do not change the scaling problem of [autoplace.md](autoplace.md) (pure-Python SA at ~1,000 moves/s), which needs a compiled cost kernel.

## Code

- **Archived:** [`autoplace`](https://github.com/magnetic-trowel/HaslamPCB/tree/archive/research-prototypes-2611/tools/research/autoplace) removed from HEAD on 2026-11-15; code kept at tag `archive/research-prototypes-2611` (main [ca98570](https://github.com/magnetic-trowel/HaslamPCB/commit/ca98570edba288d631e2c4c2d1f56e128049b51e)). Last change on main: [e822cf3](https://github.com/magnetic-trowel/HaslamPCB/commit/e822cf31fa4b572b19571644aef2eb1ec9ab8eca) (2026-10-27, import from the research branch, path fixes only); last change on the research branch: `bb952a0` (2026-11-01, docs only) at tag `archive/autoplace-kae-router`. Run it from a checkout of the tag.

`tools/research/autoplace/place.py --router haslam` (`_route_haslam`, `route_probe`); speed-ups in `_Cells`, `_crossings`, `_within`, `_legal_mask`. `haslam` itself is described in the routing area.

## Related

- [autoplace.md](autoplace.md): the placer, arms and 14-board results.
- [Placement area map](README.md); [routing area map](../routing/README.md) for haslam.
