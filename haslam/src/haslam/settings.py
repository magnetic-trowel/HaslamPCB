# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A run's settings: one validated set of overrides, read by every module whatever options dict reaches it.

The modules keep their own defaults (a `DEFAULTS` dict each, listed in REGISTRY). Options used to reach them only by
hand: each caller built a dict for the call it made, so a key a user set could be dropped on the way (pdist-pd2:
`--set width_drop=1` reached the placer and never the routing plan; window re-routes never saw `bridge.*` keys).
Now:

1. A command line takes `--set KEY=VALUE` and calls `use(pairs)`: each key is checked against the registry (a key no
   module declares is an error, not a silent no-op) and the run's overrides are exported as one environment variable
   (HASLAM_SET, JSON), which every child process inherits.
2. A module resolves its options with `merge(ns, DEFAULTS, opts)` (never `{**DEFAULTS, **opts}`): the run's overrides
   for its namespace win over the caller's dict and the defaults. The placement and routing limits (namespace "",
   haslam.route.constraints.DEFAULTS) are read by constraints.setting(), which looks here first.

Keys are checked strictly, because the commands are often written by an LLM:
- `ns.key` sets one module's option (`bridge.neckdown`, `finish.parts`); a bare key is accepted only when exactly one
  namespace declares it (a limit such as `width_role_floor`). A bare key several modules declare (`operating`,
  `passes`) is an error that lists the qualified names: the command must say which module it means. If a later change
  makes a bare key ambiguous, commands using it fail loudly instead of changing meaning.
- An unknown key is an error with the closest known keys; a value must fit the declared default's type (a switch takes
  true/false/0/1, a number takes a number or "auto", a list takes a,b or JSON; a default of None or a word takes anything).
Precedence, highest first: the run's override, the board's project text variable (limits only), the caller's dict,
the default. Where a setting overrides something KiCad defines (the project's HASLAM_<NAME> text variable, a net
class's track width), the run does as it says and records a notice (`notice()`; the command line adds `notices()` to
its report's hazards). A shell sets a run's overrides with `export HASLAM_SET=$(python -m haslam.settings KEY=VALUE ...)`.
"""
from __future__ import annotations

import importlib
import json
import os

ENV = "HASLAM_SET"
LIMITS = "limits"               # the explicit name of namespace "" (the placement and routing limits): limits.KEY

# namespace -> (module, its defaults dict). "" is the placement and routing limits (constraints.setting()).
REGISTRY = {
    "": ("haslam.route.constraints", "DEFAULTS"),
    "ground_grid": ("haslam.elastic.grounds.grid", "DEFAULTS"),
    "ground_plane": ("haslam.elastic.grounds.plane", "DEFAULTS"),
    "elastic_outline": ("haslam.elastic.outline", "DEFAULTS"),
    "bridge": ("haslam.route.bridge", "DEFAULT_OPTS"),
    "incremental": ("haslam.route.incremental", "DEFAULTS"),
    "finish": ("haslam.route.finish", "DEFAULTS"),
    "critical": ("haslam.route.critical", "DEFAULTS"),
    "critical_taut": ("haslam.route.critical_taut", "DEFAULTS"),
    "power_copper": ("haslam.route.power_copper", "DEFAULTS"),
    "taut": ("haslam.route.taut", "DEFAULTS"),
    "pair_relay": ("haslam.route.pair_relay", "DEFAULTS"),
    "pad_balance": ("haslam.route.pad_balance", "DEFAULTS"),
    "return_vias": ("haslam.route.return_vias", "DEFAULTS"),
    "ref_planes": ("haslam.route.ref_planes", "DEFAULTS"),
    "width_human": ("haslam.route.width_human", "DEFAULTS"),
    "loop": ("haslam.joint.loop", "DEFAULTS"),
    "stages": ("haslam.joint.stages", "STAGE_KEYS"),     # keys only (no defaults: each stage reads its own fallback)
}


# One fact several modules keep a copy of: set it at its owner (namespace; "" the limits) and every copy reads it.
SHARED = {
    "operating": "",            # the board's operating facts (JSON): limits, finish, power_copper, taut
    "arc_policy": "",           # corners of shaped copper: limits, critical, critical_taut
    "tighten": "critical",      # the critical session's tightening, which critical_taut carries out
    "tighten_passes": "critical",
    "tighten_pours": "critical",
    "tighten_tol": "critical",
    "zone_above_a": "finish",   # finish's power-copper pour threshold, handed to power_copper
    "module_clock": "loop",     # the module stage keeps its clock: the loop's switch, which the stages read too
}
# Different settings that share a name: always named in full (bridge.passes, incremental.passes, taut.passes).
DISTINCT = frozenset({"ball_escapes", "drc_budget", "finish", "margin", "passes", "rails", "router_share",
                      "step", "pour"})


class SettingError(ValueError):
    """A --set key no module declares, a bare key several modules declare, or a value of the wrong type."""


def declared(ns):
    """The keys namespace `ns` declares (its defaults dict, or a set of keys)."""
    mod, attr = REGISTRY[ns]
    return getattr(importlib.import_module(mod), attr)


def value(text):
    """A --set value: JSON where it parses (1, 0.5, true, "x", [..]), else the text."""
    try:
        return json.loads(text)
    except ValueError:
        return text


def known_keys():
    """Every key a command may set: bare limits and the qualified name of every module option."""
    out = set(declared("")) | {f"{LIMITS}.{k}" for k in declared("")}
    for ns in REGISTRY:
        if ns:
            out |= {f"{ns}.{k}" for k in declared(ns)}
    return out


def _unknown(key, why):
    import difflib
    near = difflib.get_close_matches(key, sorted(known_keys()), n=3, cutoff=0.6)
    return SettingError(f"--set {key}: {why}" + (f"; did you mean {' or '.join(near)}?" if near else ""))


def qualify(key):
    """The registry's name for a --set key: 'ns.key', or the bare key of the one namespace that declares it."""
    if "." in key:
        ns, k = key.split(".", 1)
        ns = "" if ns == LIMITS else ns
        if ns not in REGISTRY or (ns == "" and not key.startswith(LIMITS + ".")):
            raise _unknown(key, f"no namespace {ns!r} (known: {LIMITS}, {', '.join(n for n in REGISTRY if n)})")
        if k not in declared(ns):
            raise _unknown(key, f"{REGISTRY[ns][0]}.{REGISTRY[ns][1]} has no {k!r}")
        return key if ns else k
    if key in SHARED:                  # one fact: set at its owner, read by every module that keeps a copy
        return key if SHARED[key] == "" else f"{SHARED[key]}.{key}"
    own = owners(key)
    if not own:
        raise _unknown(key, "no module declares it")
    if len(own) > 1:
        raise SettingError(f"--set {key}: {', '.join(n or 'the limits' for n in own)} each have a different {key!r}; "
                           f"name the one you mean: {' or '.join(f'{n or LIMITS}.{key}' for n in own)}")
    return key if own[0] == "" else f"{own[0]}.{key}"


def split_list(v):
    """The items of a list given as text ("a, b"), or as a list already."""
    return [x.strip() for x in v.split(",") if x.strip()] if isinstance(v, str) else list(v)


def _list_value(key, v, default):
    """A list setting's value: a JSON list, or its items with commas between them (numbers where the default holds
    numbers). A bare string would be read letter by letter."""
    numbers = bool(default) and all(isinstance(x, (int, float)) for x in default)
    if numbers and isinstance(v, (int, float)) and not isinstance(v, bool):
        v = [v]
    if not isinstance(v, (str, list, tuple)):
        raise SettingError(f"--set {key}={v!r}: a list, as a,b or [\"a\", \"b\"] (default {default!r})")
    items = split_list(v)
    if numbers:
        items = [value(x) if isinstance(x, str) else x for x in items]
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in items):
            raise SettingError(f"--set {key}={v!r}: a list of numbers (default {default!r})")
    return items


def check_value(key, v):
    """The value fits the declared default's type (SettingError otherwise)."""
    ns, k = key.split(".", 1) if "." in key else ("", key)
    d = declared(ns)
    if not isinstance(d, dict):
        return v                       # a set of keys (the stages'): no defaults to check against
    default = d[k]
    if isinstance(default, (list, tuple)):
        return _list_value(key, v, default)
    if default is None or isinstance(default, (str, dict)):
        return v
    if isinstance(default, bool):
        if v in (True, False, 0, 1):
            return bool(v)
        raise SettingError(f"--set {key}={v!r}: a switch takes true, false, 1 or 0")
    if isinstance(default, (int, float)):
        if isinstance(v, (int, float)) and not isinstance(v, bool) or v == "auto":
            return v
        raise SettingError(f"--set {key}={v!r}: a number (default {default!r}) or \"auto\"")
    return v


def owners(key):
    """The namespaces a bare key reaches."""
    return [ns for ns in REGISTRY if key in declared(ns)]


def parse(pairs):
    """{qualified key: value} of --set KEY=VALUE pairs (SettingError on a key no module declares)."""
    out = {}
    for kv in pairs or ():
        k, sep, v = kv.partition("=")
        if not sep:
            raise SettingError(f"--set {kv}: expected KEY=VALUE")
        q = qualify(k.strip())
        out[q] = check_value(q, value(v))
    return out


def use(pairs):
    """Validate --set pairs and make them this run's overrides (exported: child processes inherit them). Returns the
    run's overrides (those inherited from a parent, updated by these)."""
    run = dict(current())
    run.update(parse(pairs))
    os.environ[ENV] = json.dumps(run, sort_keys=True)
    return run


_CACHE = (None, {})


def current():
    """The run's overrides {qualified key: value} ({} outside a command that took --set)."""
    global _CACHE
    raw = os.environ.get(ENV) or ""
    if raw != _CACHE[0]:
        _CACHE = (raw, json.loads(raw) if raw else {})
    return _CACHE[1]


_NOTICES = {}


def notice(code, message, objects=(), evidence=None, severity="info"):
    """Record once that the run does something a setting asked for over what KiCad defines (see the module docstring).
    The command line puts notices() into its report's hazards (category data)."""
    _NOTICES.setdefault((code, message), dict(code=code, severity=severity, category="data", message=message,
                                             objects=[str(o) for o in objects], **({"evidence": evidence} if evidence else {})))


def notices():
    """The notices recorded in this process, in order."""
    return list(_NOTICES.values())


def _run_key(ns, k):
    return k if ns == "" else f"{ns}.{k}"


def overrides(ns=""):
    """The run's overrides of namespace `ns`, by the module's own key: its own settings, and the shared facts it keeps a
    copy of (SHARED) as set at their owner (its own qualified setting wins over the owner's)."""
    run = current()
    if not run:
        return {}
    out = {}
    for k in declared(ns):
        owner = SHARED.get(k)
        if owner is not None and owner != ns and _run_key(owner, k) in run:
            out[k] = run[_run_key(owner, k)]
        if _run_key(ns, k) in run:
            out[k] = run[_run_key(ns, k)]
    return out


def merge(ns, defaults, opts=None, *more):
    """A module's options: its defaults, then any further layers (`more`, e.g. an intent's), the caller's dict, and
    the run's overrides of its namespace on top."""
    if ns not in REGISTRY:
        raise KeyError(f"settings namespace {ns!r} is not registered in haslam.settings.REGISTRY")
    out = dict(defaults)
    for layer in more:
        out.update(layer or {})
    out.update(opts or {})
    out.update(overrides(ns))
    return out


def main(argv=None):
    """`python -m haslam.settings KEY=VALUE ...`: the validated overrides as HASLAM_SET's JSON (exit 2 on a bad key)."""
    import sys
    try:
        print(json.dumps(parse(sys.argv[1:] if argv is None else argv), sort_keys=True))
    except SettingError as e:
        print(str(e), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
