<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Run locally

## Portable skill

When the skill directory contains `scripts/haslam-review.pyz`, you can run
the packaged reviewer directly. Verify the original archive checksum from
a trusted source first. Extract the complete `review-pcb` directory into
the host's skills directory. Keep the script and references together.
Python 3.11+, NumPy, SciPy 1.12+ and Shapely 2.1+ are required. With those
libraries present the zipapp needs no installation, network or editor.

```sh
python -I "/path/to/review-pcb/scripts/haslam-review.pyz" --help
```

Resolve the script path relative to `SKILL.md`. Keep the working directory
with the board and its project files. Substitute this invocation for
`haslam-review` in all examples. The isolated Python flag avoids loading
modules from the board directory. Prefer the packaged version over an
unrelated copy on PATH. If any dependencies are missing, report which
ones and use a suitable trusted environment.

Reading a saved report is lighter. With the trusted portable script and
Python 3.11+ the agent can read the handoff from a previous calculation
without the numerical dependencies. Keep the complete report for tracing
the calculation. A saved comparison is a screen unless its independent
verification is present and matches.

```sh
python -I "/path/to/review-pcb/scripts/haslam-review.pyz" --report run.json --handoff
```

## Installed command

For a HaslamPCB source installation use its existing environment and
`python -m haslam.review` in place of `haslam-review`. For a separate
install, get the small Haslam Review wheel and its checksum from a trusted
release or build it from the repository with
`python tools/review/build_wheel.py dist`. A builder needs Python 3.11+
and setuptools 77+. The reviewer needs Python 3.11+, NumPy, SciPy 1.12+
and Shapely 2.1+. It runs without a network connection or KiCad.

Verify the checksum from a trusted channel before installing. Run in the
directory containing `dist`. With compatible dependencies already present
use the exact local filename, for example

```sh
python -m pip install --no-index dist/haslam_review-0.10.12-py3-none-any.whl
python -m pip check
haslam-review --help
```

If dependencies are absent, install compatible trusted dependency wheels
in an isolated environment as well. `--no-index --find-links dist` can
resolve local copies. Standard pip resolution can fetch missing packages
if network installation is allowed. No need for the router, reference
solver, benchmark library, model API or a CAD install for a saved-board
review. Use an editor with native refill and design checks for final
comparison and verification.

Run commands in a trusted working directory. Use fresh filenames and
UTF-8 for JSON. In PowerShell use version 7+ for UTF-8 redirection.
Run `python -m haslam_review.review` from the installed environment if the
entry point is not on PATH. Request `--help` to verify feature availability
before reusing a report from another version.
