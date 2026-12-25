# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the command of a part evaluator in a test."""
import contextlib
import io


def run(module,*argv):
    """(exit status, stdout, lines of stderr)."""
    out,err = io.StringIO(),io.StringIO()
    with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
        status = module.main([str(a) for a in argv])
    return status or 0,out.getvalue(),err.getvalue().splitlines()


def refused(test,module,says,*argv):
    """The command prints one line that holds `says`, nothing else, and exits with 2."""
    status,out,err = run(module,*argv)
    test.assertEqual((status,out,len(err)),(2,'',1),err)
    test.assertIn(says,err[0])
