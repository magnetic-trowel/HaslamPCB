# SPDX-License-Identifier: GPL-3.0-or-later
"""Entry point inside the portable review skill, executed by python -I."""
import re
import sys
from importlib.metadata import PackageNotFoundError, version


def launch():
    if sys.version_info < (3,11):
        raise SystemExit("Haslam Review requires Python 3.11 or later.")
    if not sys.flags.isolated:
        raise SystemExit('Use python -I "path/to/haslam-review.pyz" with your normal review arguments.')
    # Report readers and help use only the standard library. The CLI
    # still validates all combinations, including the explicit file paths.
    flags={v.split("=",1)[0] for v in sys.argv[1:]}
    saved_choice = {v for v in flags if v.startswith("-")} == {"--report","--variant"}
    if (saved_choice or {"--report","--handoff"}<=flags or
            flags & {"--drc-report","--router-report","--help","-h"}):
        from haslam_review.review.__main__ import main
        return main()
    required = []
    for package,minimum in (("numpy",None),("scipy",(1,12)),("shapely",(2,1))):
        try:
            found = re.match(r"(\d+)\.(\d+)",version(package))
            if found and (not minimum or tuple(map(int,found.groups())) >= minimum):
                continue
        except PackageNotFoundError:
            pass
        required.append(package+(">=%d.%d"%minimum if minimum else ""))
    if required:
        raise SystemExit("The portable reviewer needs a trusted environment with " + ", ".join(required))
    from haslam_review.review.__main__ import main
    return main()


if __name__ == "__main__":
    raise SystemExit(launch())
