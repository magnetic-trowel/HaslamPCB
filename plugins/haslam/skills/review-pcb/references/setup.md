<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Run locally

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
python -m pip install --no-index dist/haslam_review-0.10.1-py3-none-any.whl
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
