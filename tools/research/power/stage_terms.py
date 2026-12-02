# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The stage terms' reader now lives in haslam.stage.terms; this module re-exports it for the research scripts."""
from haslam.stage.terms import *  # noqa: F401,F403
from haslam.stage.terms import _is_cell, _norm  # noqa: F401
