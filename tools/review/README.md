# Haslam Review wheel

Version 0.4 adds intent and access checks, conflict-aware placement,
copper proposals and replay of multiple layouts on matched meshes.
Read the [skill workflow](../../plugins/haslam/skills/review-pcb/references/layout.md)
and [R7 results](../../docs/research/physics/review-r7.md).
The [benchmark harness](campaign/README.md) is optional and uses separate
native dependencies and model access. It is excluded from the offline wheel.

Version 0.3 added offline placement search and compact edit reports.
See [the R6 experiment](../../docs/research/physics/review-r6.md) for
the editor contract, comparisons and limits. The optional native routing
and verification harness is separate from the wheel.

Build from a trusted checkout with Python 3.11 or newer and setuptools 77+
installed in the builder. The build stages selected shared modules in a
temporary directory and uses a separate Python namespace so installing the
wheel does not overwrite the full solver. No network calls during build.

```sh
python tools/review/build_wheel.py dist
(cd dist && sha256sum -c haslam_review-*.whl.sha256)
```

For a target machine with compatible NumPy, SciPy (1.12+) and Shapely (2.1+)
already available, only transfer the wheel and the review-pcb skill folder.
Verify the checksum against a trusted build. From that Python environment use
`python -m pip install --no-index dist/haslam_review-*.whl`. If dependencies
are missing, prepare the wheelhouse on a matching OS, architecture and Python
version with internet access. An offline installation then needs only the
wheelhouse, the skill folder and Python with pip.

```sh
python -m pip download --only-binary=:all: -d wheelhouse dist/haslam_review-*.whl
python -m venv review-env
review-env/bin/python -m pip install --no-index --find-links wheelhouse haslam-review
review-env/bin/python -m pip check
review-env/bin/haslam-review board.kicad_pcb --two-pad
```

On Windows use the corresponding executables in `review-env\Scripts`. The
examples use a POSIX shell. Use the exact wheel path where globbing is absent.
No public package index release is assumed. The wheel includes GPL-3.0-or-later
license text. Preserve applicable licenses when redistributing dependencies.

See the [DC guide](../../docs/research/physics/review-dc.md) for commands,
field meanings, coverage and benchmark generation. To compare an isolated
installation with local standalone benchmark results, run the following on
the same fixtures with matching numerical dependency versions.

```sh
review-env/bin/python -I tools/review/check_install.py native standalone --reference reference --tracks
```

The [review skill](../../plugins/haslam/skills/review-pcb/SKILL.md) operates
independently from the design-pcb installation and the full KiCad toolchain.

See [request examples](../../plugins/haslam/skills/review-pcb/references/checks.md)
for the component, return, loop and edit requests, batch syntax and Pareto
comparison. The [neutral JSON format](../../docs/research/physics/review-neutral.md)
works without a KiCad board. The [acceptance report](../../docs/research/physics/review-acceptance.md)
describes measurements and remaining model limitations.

A trusted editor may supply an external JSON record with `--refill-record`.
It must include `refilled` set to true, a nonempty `producer`, and the exact
`board_sha256` and `fill_inputs_sha256` for the refilled output, including
its applicable project sidecars. The tool checks binding only. It cannot
authenticate a producer. The record bypasses the reused-island suspicion
on a candidate. Missing or unsupported fills stay unresolved and saved
geometry stays conditional.
