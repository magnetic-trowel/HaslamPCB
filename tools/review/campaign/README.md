# Astra 6.3 paired PCB campaign

Use this harness only on designs authorized for the selected model service.
The installed reviewer never uploads layouts. Running sessions.ps1 explicitly
sends netlist, footprint, test condition and feedback data to the signed-in
Codex service. Keep queue files local. They contain private thread IDs.

## Local setup

Use a fresh working directory W for each experiment. Use a second new
absolute directory T for editor messages, accessible by both PowerShell 7
and the route host. Set T in the environment. Copy the Python files from
this directory to W, except project.py which runs from the repository.
Start in W. Install the full Haslam environment and the standalone wheel
together. Configure KiCad CLI and its pcbnew Python interpreter through
HASLAM_KICAD_CLI and HASLAM_KICAD_PYTHON. Configure the normal Haslam Java
router with HASLAM_FR_XMX=1g and HASLAM_FR_SLOTS=4. Set OPENBLAS_NUM_THREADS,
NUMBA_NUM_THREADS and HASLAM_WORKERS to 1. The grader needs
tools/research/converter on PYTHONPATH. Use trusted local paths and inputs.
The fixtures are not bundled with the skill.

1. Supply one source kicad_pcb per key of briefs.TESTS, e.g. buck5.kicad_pcb.
   Verify their identities, permissions, interfaces and loads first.
   Run `python prepare.py /path/to/fixtures` then `python floorplans.py`.
   Save the shuffled manifest and the input hashes. The trial used default
   project rules on all sides. Do not reuse it for project-specific rules.
2. Independently run `python verify.py buck5 data/buck5/human.kicad_pcb reference/buck5`
   for each key with corresponding paths. Preserve reference/ outside the
   editor. Do not put human poses or scores into prompts.
3. Run `python -u host.py` and `python -u grade.py` concurrently in separate
   local processes. From PowerShell with access to T and approval for the
   model service run `./sessions.ps1 -Folder /path/to/T/queue -Workers 3`.
   Each job resumes its own read-only thread. Keep the same worker count on
   restart. The old launcher must have exited. A STOP file in T/queue stops
   dispatch between calls. Inspect interrupted .in files and any errors
   before resuming. Never silently substitute a fresh thread.
4. Wait for the 432 decisions and for both Python processes to exit.
   Stop the launcher by creating T/queue/STOP. Run
   `python results.py "$T"`, `python audit.py "$T"` and
   `python render.py "$T/index.json" "$T"` from W. Rendering uses Pillow
   and DejaVu Sans. The partial mode of results.py is for debugging only.
   Its index shows first layouts and overwrites the final index.
5. The optional local replay uses
   `python /path/to/tools/review/campaign/project.py "$T/queue" --verify-path "$PYTHONPATH"`.
   Run again with --holdout for manifest positions 13–36. Only the original
   first decisions are used. Use fresh directories when changing algorithms.
   Keep this evidence separate from the registered editor sessions.

## Reading the outputs

- candidates.csv includes every A, B and human baseline. Native errors,
  unconnected items or a failed independent planar comparison veto ranking.
  Probe sums use the explicit tests in briefs.py. Full solver nominal loss
  uses separately inferred excitation. Match scopes, facts, completeness
  and mesh coverage before comparing. Read stats.json for all individual
  nets, sampled corners, observation identities, assumptions and failures.
- sessions.csv counts the last cumulative usage record per thread, including
  cached input once. Model seconds and editor seconds are sums of elapsed
  calls and may overlap across workers. Shared seed placement, startup
  experiments and independent grading are outside these two columns.
- frontiers.csv compares per-net probe loss and drop within one board. The
  range front retains sample overlap. Fine-front inclusion is an internal
  consistency check. It cannot prove that the search found every good design.
- index.json shows the lowest fine probe sum per arm from eligible final
  selections. No cross-board scalar score is meaningful. The separate
  projection/ directories retain local follow-up diagnostics.
- Run outcomes.py followed by bundle.py with the same output directory to
  summarize and export. The local ZIP omits private service logs and replaces
  workstation paths in external model links and plot destinations. See
  portable-paths.json for original and distributed hashes. No 3D models
  are supplied. A projected layout in pairs.json refers to its source path.
  The ZIP contains the checked copy in the sibling checked directory, or
  checks/JOB/A for unchanged layouts.
