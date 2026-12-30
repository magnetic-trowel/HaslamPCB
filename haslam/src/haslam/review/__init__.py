# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline PCB review and optional copy-only trials. No external processes."""
__version__ = "0.10.14"


def cli_threads():
    """Size the CLI's many short BLAS operations before importing NumPy.

    Respect process-level settings. Importing the library never changes
    thread counts in an embedding application.
    """
    from os import environ
    for key in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","BLIS_NUM_THREADS","VECLIB_MAXIMUM_THREADS"):
        environ.setdefault(key,environ.get("OMP_NUM_THREADS","1"))
