# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The kicad-cli command of this installation, as the rest of the pipeline finds it."""
import os
import shlex


def kicad_cli():
    """HASLAM_KICAD_CLI, else kicad-cli behind HASLAM_KICAD_WRAP (KiCad in a container; empty when it is installed)."""
    own = os.environ.get('HASLAM_KICAD_CLI')
    if own:
        return [own] if os.path.exists(own) else shlex.split(own)          # a path may hold spaces
    return shlex.split(os.environ.get('HASLAM_KICAD_WRAP',''))+['kicad-cli']
