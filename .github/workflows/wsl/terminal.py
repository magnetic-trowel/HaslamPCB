# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a command in a terminal and type the test user's password when sudo asks for it."""
import os
import pty
import sys

out = []


def read(fd):
    data = os.read(fd, 1024)
    out.append(data)
    if b"password for" in b"".join(out)[-200:]:
        out.clear()
        os.write(fd, b"maker\n")
    return data


sys.exit(os.waitstatus_to_exitcode(pty.spawn(sys.argv[1:], read)))
