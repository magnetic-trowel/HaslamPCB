# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify supplied project and rule files before issuing an editor action.

Missing optional files permit board or library defaults. Never advertise
an edit against defaults substituted for a damaged or rejected file.
"""
from hashlib import sha256
import math
import re
from threading import Lock

from .summary import parse_json


class RuleInputError(ValueError):
    def __init__(self, suffix, reason):
        super().__init__(f"{suffix} {reason}. Restore the project and rules and repeat the review.")
        self.suffix = suffix
        self.reason = reason

    def report(self):
        return dict(schema="haslam.review.blocked/1", section="rules",
                    file_type=self.suffix, reason=self.reason, step=str(self))


def _mapping(data, key):
    value = data.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError("expected an object")
    return value


def _numbers(row, names):
    for key in names:
        value = row.get(key)
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
            raise ValueError("invalid dimension")


def _project(text):
    from haslam.board.kicad_file import RULE_DEFAULTS
    p = parse_json(text)
    if not isinstance(p, dict):
        raise ValueError("expected a project")
    settings = _mapping(_mapping(p, "board"), "design_settings")
    rules = _mapping(settings, "rules")
    _numbers(rules, (*RULE_DEFAULTS, "solder_mask_to_copper_clearance"))
    nets = _mapping(p, "net_settings")
    for cls in nets.get("classes") or ():
        _numbers(cls, ("clearance", "track_width", "via_diameter", "via_drill",
                       "microvia_diameter", "microvia_drill", "diff_pair_width",
                       "diff_pair_gap", "priority"))
    for key in ("classes", "netclass_patterns"):
        if nets.get(key) is not None and not isinstance(nets[key], list):
            raise ValueError("invalid net settings")
    assignments = _mapping(nets, "netclass_assignments")
    for values in assignments.values():
        if not isinstance(values, str) and not (isinstance(values, list)
                                               and all(isinstance(n, str) for n in values)):
            raise ValueError("invalid netclass assignment")


def fingerprints(path, *, validate=False):
    result = {}
    if path.suffix.lower() == ".json":
        return result
    for ext in (".kicad_dru", ".kicad_pro"):
        f = path.with_suffix(ext)
        try:
            try:
                f.lstat()
            except FileNotFoundError:
                continue
            if not f.is_file():
                raise RuleInputError(ext, "expected a readable regular file")
            raw = f.read_bytes()
            if validate:
                text = raw.decode("utf-8-sig")
                if ext == ".kicad_pro":
                    _project(text)
            result[ext] = sha256(raw).digest()
        except RuleInputError:
            raise
        except (OSError, UnicodeError, ValueError, TypeError, AttributeError,
                OverflowError, RecursionError) as exc:
            raise RuleInputError(ext, "unreadable or invalid") from exc
    return result


# The static custom-rule reader temporarily sets a board layer vocabulary.
_rule_read = Lock()


def checked(path, tree, original):
    from haslam.board.kicad_file import read_rules
    try:
        with _rule_read:
            rules = read_rules(path, tree, warn_rejection=False)
    except (OSError, TypeError, ValueError, AttributeError, IndexError, OverflowError) as exc:
        raise RuleInputError(".kicad_pro / .kicad_dru", "could not load rules") from exc
    if rules.dru_rejected:
        # Report the location without copying arbitrary rule text, paths
        # or a second (fallback) instruction into the editor's response.
        match = re.search(r":(\d+):(\d+): error:", rules.dru_rejected)
        location = f" at line {match[1]}, column {match[2]}" if match else ""
        raise RuleInputError(".kicad_dru", "rejected by the static rule check"+location)
    current = fingerprints(path)
    for ext in original.keys() | current.keys():
        if original.get(ext) != current.get(ext):
            raise RuleInputError(ext, "changed during review")
        if path.with_suffix(ext).name not in rules.source:
            raise RuleInputError(ext, "not loaded by the board reader")
    return rules
