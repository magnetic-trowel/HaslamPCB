<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Freerouting fork patches (`freerouting-patches`)

Scope: changes to the magnetic-trowel/freerouting fork that are measured in HaslamPCB but not merged into the fork
yet, as patches against the pinned build, and how to build one beside the pinned jar. Not here: the measurements ->
[power_width_bench](../power_width_bench/README.md); the bridge options that switch them on ->
`haslam/src/haslam/route/bridge.py` (DEFAULT_OPTS `neck_rewiden`, `neck_rewiden_end`, `neck_rewiden_keepout_um`,
`neck_corridor_um`).
Keys: freerouting patch, neck_rewiden, NeckRewidener, neck_corridor_um, neck corridor, neck_rewiden_end, end sweep,
06d2686-neck3, width_sweep, WidthSweep, neck_steps, 0002, lab-ws2

## `0001-neck-rewiden-corridor.patch` (against 06d2686)

Three settings under `autorouter`, all off by default (the patched build routes exactly as 06d2686 without them):

| Setting | Type | What it does |
|---|---|---|
| `neck_rewiden` | int, 0 | After a connection is routed by the necked retry (`retryConnectionNecked`, also its start_necked path), `NeckRewidener` walks each new neck-width trace of the net in 0.1 mm pieces, gives each piece the widest candidate width that clears every obstacle (class width; with n > 1 also n - 1 widths evenly between neck and class), and re-inserts the trace split into runs of equal width. Geometry and end points are unchanged; each run is re-checked with the board's clearance test (`checkPolylineTrace` rules) before insertion. Logs per call the obstacles that kept class width out (`Neck rewiden net '...': ... below class width beside: [pin L301.1 ... mm] ...`). |
| `neck_rewiden_end` | bool, false | With `neck_rewiden`: do it once in `RoutingPipeline` after the pass loop and its fallbacks, on every unfixed trace at or above the neck width and below its class width, instead of after each connection; pieces within `neck_rewiden_keepout_um` (default 2000) of the airline of a connection still open keep their width, so the widened copper takes no room the later repair / last mile needs. |
| `neck_corridor_um` | double, 0 | The necked retry first searches with the maze's door and room width test (`MazeSearchEngine.expandToRoomDoors`) at the class width except within this radius of the connection's pin centres, and lays the found path at the neck width (`neck_rewiden` then widens it); only if that fails the plain necked search. A necked route then follows a channel the class width fits beyond the pins instead of the narrowest gap. |

Files: `NeckRewidener.java` (new), `AutorouteConnectionRouter` (hook, corridor attempt), `AutorouteControl` +
`MazeSearchEngine` (corridor width), `BatchAutorouter` / `AutorouterSettings` (settings, counters), `AutorouteBatchLoop`
(summary log lines), `RoutingPipeline` (end sweep), test `NeckRewidenerTest` (7 cases: gap kept necked, width steps,
older traces untouched, start_necked route re-widened, corridor avoids / may use a gap, end sweep keeps open
connections' surroundings narrow).

Tests: `NeckRewidenerTest` and `StartNeckedTest` pass (11/11), run against the built jar with a minimal JUnit stand-in
because Maven Central answered 429 for the fork's test dependencies (JUnit, Mockito, ArchUnit are not in the offline
Gradle cache here); run `./gradlew test --tests 'app.freerouting.autoroute.pipeline.*'` on a host with them.

## `0002-width-sweep-and-corridor.patch` (against 37b1a8b, the pinned build)

Three commits: the fork's own `width/neck-rewiden` branch (bc68f2a: `autorouter.neck_rewiden` bool, `neck_steps`),
then HaslamPCB's. Settings under `autorouter`, all off by default (`lab0` in the bench routes as 37b1a8b):

| Setting | Type | What it does |
|---|---|---|
| `neck_steps` | list, empty | (fork) the necked retry tries these fractions of the class width before the neck width. |
| `neck_corridor_um` | double, 0 | 0001's corridor, on the newest fork: the necked retry first searches with the class width except within this radius of the connection's pin centres (`AutorouteControl.corridorAppliesAt`, `MazeSearchEngine`), lays the path at the neck width, else the plain necked search. |
| `width_sweep` | int, 0 | `WidthSweep`, run by `RoutingPipeline` after the optimiser (also after a timeout, within the grace period): 1 re-widens every trace narrower than its class in place (`NeckRewidener`, class, 3/4, 1/2 per 0.1 mm piece); 2 then re-inserts each still-narrow trace at class, 3/4, 1/2 width with the interactive router's push-and-shove (`insertForcedTracePolyline`), undone (`board.undo`) if a net near it gains an open connection or the region gains a clearance violation. Traces within `width_sweep_keepout_um` (2000) of an open connection's airline keep their width; nets with a class below `width_sweep_min_class_um` (0) are skipped. Logs `width_sweep: mode= narrow_traces= widened= ... shove_kept= ...`. |

Measured in [power_width_bench](../power_width_bench/README.md) ("Width sweep arms"): `cor+ws2+steps` (all three) is
-7.8 mm too-narrow length per board-seed, better on 12/12, no completion or DRC cost. Not merged into the fork (no push
access from the session that wrote it); no unit test for `WidthSweep` yet (the fork's test dependencies were not in the
offline Gradle cache). Build as above from the pinned checkout at 37b1a8b with `git am`, install as
`haslam-freerouting-fork-lab-ws2`, and route with
`HASLAM_FR_EXTRA="autorouter.neck_corridor_um=2000;autorouter.width_sweep=2;autorouter.neck_steps=0.75,0.5"`.

## Build beside the pinned jar

```bash
SRC=$HOME/.cache/haslambench/src/freerouting          # the fork checkout at 06d2686
P=$PWD/tools/research/routing/freerouting-patches/0001-neck-rewiden-corridor.patch
W=$(mktemp -d)/fr && git -C "$SRC" worktree add --detach "$W" 06d2686 && git -C "$W" apply "$P"
(cd "$W" && ./gradlew -q --offline --max-workers=1 -Dorg.gradle.parallel=false executableJar)  # drop --offline once
PIN=$HOME/.cache/haslambench/haslam-freerouting-fork-06d2686
D=$PIN-neck3 && mkdir -p "$D/bin" "$D/lib"
ln -sfn "$PIN/lib/runtime" "$D/lib/runtime" && cp "$PIN/bin/freerouting" "$D/bin/"
cp "$W"/build/libs/*-executable.jar "$D/lib/freerouting.jar"
```

1. Use the pinned build's jlink runtime (same JDK 25 modules); never overwrite `haslam-freerouting-fork-06d2686`.
2. Gradle: one worker and no parallel project builds, `--offline` when the cache holds the build's dependencies; on a
   429 from Maven Central wait and retry once or twice, never in a loop (CLAUDE.md, "Fetching from external sources").
3. Point the bridge at it per run: `HASLAM_BRIDGE_FREEROUTING=$D/bin/freerouting` (the power_width_bench arms
   `nd_rewiden*`, `nd_rwend`, `nd_corridor*` do this in their command). Builds used for the bench results:
   `-rewiden` (neck_rewiden only), `-neck2` (+ corridor), `-neck3` (+ end sweep); the patch is `-neck3`.
