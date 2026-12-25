# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""KiCad 10's design-rule resolution for a pair of items, in Python.

KiCad's DRC engine (pcbnew/drc/drc_engine.cpp, DRC_ENGINE::EvalRules) is not exposed to
SWIG. Item methods that call it with no partner item (GetOwnClearance, a track's
GetWidthConstraint, a via's GetDrillConstraint) are, and haslam.route uses them as probes; the
constraints between two items (a routed track and a pad, two classes of tracks) need the
resolution itself, which this module ports:

1. Clearance and hole clearance: a local override on either item (pad, else its footprint)
   wins, floored at the board minimum (hole minimum for hole clearance).
2. Otherwise every rule for the constraint type is tried in order: the implicit board-setup
   rule, the netclass rules (clearance rules sorted by value, so the larger of the two items'
   classes wins), then the custom .kicad_dru rules in file order. A matching rule replaces
   what is set before it; conditions are commutative (A,B or B,A); a rule's layer must
   contain the layer under test.
3. A custom winner is final. An implicit clearance is then raised to either item's local
   clearance and to the board minimum; a diff-pair gap to the board minimum.

Conditions are KiCad's expression language (pcbnew/pcbexpr_*.cpp): A./B. properties,
functions, ==, != (string compares are case-insensitive and honour * and ? wildcards; an
undefined value compares false both ways), <, >, &&, ||, !, numbers with units (conditions
compute in nm, as KiCad's do, so a bare number is nm).
Geometry-dependent functions (intersectsArea, intersectsCourtyard, enclosedByArea, ...)
cannot be known before routing; `evaluate(..., geometric=True|False)` decides them, and
`strictest()` takes the tighter result of both, so a relaxation inside an area is ignored
and a tightening applies everywhere.

Items are dicts: type ('Track', 'Via', 'Pad', 'Zone', 'Graphic', 'Text'), net, netclass
(KiCad's effective name, e.g. 'HS,Default'), copper (bool), connected (bool), plated,
pad_type, fab_property, ref and lib (parent footprint), width, via_type, drilled, name,
override and local (clearances in mm), layers. Values are mm.
"""
import fnmatch
import re
import sys
from pathlib import Path
from dataclasses import dataclass, field

from haslam.board import sexpr
from haslam.board.dru_value import constraint_value, unread

UNITS = {"mm": 1.0, "mil": 0.0254, "in": 25.4, "um": 0.001, "nm": 1e-6, "deg": 1.0}
# Conditions compute as KiCad does, in its internal units: lengths in nm, angles in degrees, so a
# bare number is nm (A.Width > 200000 is 0.2 mm) (drc-rule-language-reference.md: unitless = nm)
COND_UNITS = {u: (1.0 if u == "deg" else f * 1e6) for u, f in UNITS.items()}
LENGTH_KEYS = {"width", "hole_x", "hole_y"}   # item values in mm that conditions see in nm
CLEARANCE_TYPES = ("clearance", "hole_clearance", "edge_clearance", "physical_clearance",
                   "physical_hole_clearance", "courtyard_clearance", "silk_clearance")
GEOMETRIC = {"intersectsarea", "insidearea", "enclosedbyarea", "intersectscourtyard",
             "insidecourtyard", "intersectsfrontcourtyard", "insidefrontcourtyard",
             "intersectsbackcourtyard", "insidebackcourtyard", "intersectskeepout"}


class Undefined:
    """KiCad's VT_UNDEFINED: a property the item does not have."""
    def __repr__(self):
        return "undefined"


UNDEF = Undefined()


# ----------------------------------------------------------------------------- parsing
_TOK = re.compile(r"""\s*(?:
    (?P<num>\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+)(?P<unit>mm|mil|in|um|nm|deg)?
  | '(?P<str>(?:[^'\\]|\\'|\\(?!'))*)(?:'|$)
  | (?P<id>[A-Za-z_][A-Za-z_0-9]*)
  | (?P<op>==|!=|<=|>=|&&|\|\||[()!<>.,+\-*/])
)""", re.X)


def tokenize(text):
    out, i = [], 0
    text = text.strip()
    while i < len(text):
        m = _TOK.match(text, i)
        if not m or m.end() == i:
            if text[i:].strip() == "":
                break
            raise ValueError(f"cannot parse rule condition at {text[i:i + 20]!r}")
        i = m.end()
        if m.group("num") is not None:
            out.append(("num", float(m.group("num")) * COND_UNITS.get(m.group("unit"), 1.0), m.group("unit")))
        elif m.group("str") is not None:
            out.append(("str", m.group("str").replace("\\'", "'"), None))
        elif m.group("id") is not None:
            out.append(("id", m.group("id"), None))
        elif m.group("op") is not None:
            out.append(("op", m.group("op"), None))
    return out


class _Parser:
    """Recursive descent in KiCad's precedence (common/libeval_compiler/grammar.lemon), lowest
    first: && < || < comparison (non-associative) < ! < + - < * / < unary minus < primary.
    Not C's: `a && b || c` is `a && (b || c)` and `!x == y` is `(!x) == y`
    (docs/topics/kicad/drc-rule-language-reference.md)."""

    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self, kind=None, val=None):
        if self.i >= len(self.t):
            return None
        k, v, _ = self.t[self.i]
        if (kind is None or k == kind) and (val is None or v == val):
            return self.t[self.i]
        return None

    def take(self, kind=None, val=None):
        tok = self.peek(kind, val)
        if tok is None:
            raise ValueError(f"expected {val or kind} at token {self.i} in {self.t}")
        self.i += 1
        return tok

    def parse(self):
        e = self.andexpr()
        if self.i != len(self.t):
            raise ValueError(f"trailing tokens {self.t[self.i:]}")
        return e

    def andexpr(self):
        e = self.orexpr()
        while self.peek("op", "&&"):
            self.take()
            e = ("and", e, self.orexpr())
        return e

    def orexpr(self):
        e = self.cmp()
        while self.peek("op", "||"):
            self.take()
            e = ("or", e, self.cmp())
        return e

    def cmp(self):
        e = self.notexpr()
        for op in ("==", "!=", "<=", ">=", "<", ">"):
            if self.peek("op", op):
                self.take()
                return ("cmp", op, e, self.notexpr())
        return e

    def notexpr(self):
        if self.peek("op", "!"):
            self.take()
            return ("not", self.notexpr())
        return self.add()

    def add(self):
        e = self.term()
        while self.peek("op", "+") or self.peek("op", "-"):
            op = self.take()[1]
            e = ("arith", op, e, self.term())
        return e

    def term(self):
        e = self.unary()
        while self.peek("op", "*") or self.peek("op", "/"):
            op = self.take()[1]
            e = ("arith", op, e, self.unary())
        return e

    def unary(self):
        if self.peek("op", "-"):
            self.take()
            return ("neg", self.unary())
        return self.primary()

    def primary(self):
        if self.peek("op", "("):
            self.take()
            e = self.andexpr()
            self.take("op", ")")
            return e
        tok = self.take()
        if tok[0] == "num":
            return ("num", tok[1])
        if tok[0] == "str":
            return ("str", tok[1])
        if tok[0] == "id":
            name = tok[1]
            if self.peek("op", "."):
                self.take()
                attr = self.take("id")[1]
                if self.peek("op", "("):
                    self.take()
                    args = []
                    while not self.peek("op", ")"):
                        args.append(self.andexpr())
                        if self.peek("op", ","):
                            self.take()
                    self.take("op", ")")
                    return ("call", name, attr, args)
                return ("prop", name, attr)
            if name.lower() == "null":
                return ("null",)
            return ("str", name)  # bare words compare as strings
        raise ValueError(f"unexpected token {tok}")


def compile_condition(text):
    """AST of a rule condition ('' -> None, always true)."""
    text = (text or "").strip()
    if not text:
        return None
    return _Parser(tokenize(text)).parse()


# ----------------------------------------------------------------------------- evaluation
def _wild(pattern):
    return any(c in pattern for c in "*?")


def _str_eq(a, pat):
    """KiCad VALUE::EqualTo for strings: case-insensitive, wildcards in the literal."""
    if _wild(pat):
        return fnmatch.fnmatchcase(a.lower(), pat.lower())
    return a.lower() == pat.lower()


@dataclass
class Ctx:
    a: dict
    b: dict | None
    layer: str | None
    ctype: str
    geometric: bool = False
    board: "Board | None" = None


def _get(ctx, which):
    if which.upper() == "A":
        return ctx.a
    if which.upper() == "B":
        return ctx.b
    return None


_PROPS = {  # expression property (lower case, '_' for ' ') -> item key
    "type": "type", "net": "net", "netname": "net", "netclass": "netclass", "layer": "layer",
    "pad_type": "pad_type", "fabrication_property": "fab_property", "reference": "ref",
    "width": "width", "via_type": "via_type", "name": "name", "value": "value",
    "hole_size_x": "hole_x", "hole_size_y": "hole_y", "pad_shape": "pad_shape",
}


def _prop(ctx, which, attr):
    item = _get(ctx, which)
    if item is None:
        return UNDEF
    key = _PROPS.get(attr.lower(), attr.lower())
    if key == "layer":
        return ("layer", ctx.layer)
    if key not in item or item[key] is None:
        return UNDEF
    v = item[key]
    if key == "netclass":
        return ("netclass", v, item.get("constituents") or v.split(","))
    if key in LENGTH_KEYS and isinstance(v, (int, float)) and not isinstance(v, bool):
        return v * 1e6
    return v


def _eq(a, b):
    """== with KiCad's semantics; None when undefined (which makes == and != false)."""
    if a is UNDEF or b is UNDEF:
        return None
    if isinstance(a, tuple) and a[0] == "netclass" and isinstance(b, str):
        return any(_str_eq(c, b) for c in a[2]) or _str_eq(a[1], b)
    if isinstance(b, tuple) and b[0] == "netclass" and isinstance(a, str):
        return _eq(b, a)
    if isinstance(a, tuple) and a[0] == "layer" and isinstance(b, str):
        return a[1] is not None and _str_eq(a[1], b)
    if isinstance(b, tuple) and b[0] == "layer" and isinstance(a, str):
        return _eq(b, a)
    if isinstance(a, tuple) and isinstance(b, tuple) and a[0] == b[0] == "netclass":
        return a[1] == b[1]
    if isinstance(a, bool) or isinstance(b, bool):
        return float(a) == float(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-6   # lengths are nm here
    if isinstance(a, str) and isinstance(b, str):
        return _str_eq(a, b)
    return False


def _num(v):
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    return None


def _call(ctx, which, fn, args):
    f = fn.lower()
    item = _get(ctx, which)
    if f in GEOMETRIC:
        return 1.0 if (item is not None and ctx.geometric) else 0.0
    if f == "iscoupleddiffpair":
        a, b = ctx.a, ctx.b
        if not a or not a.get("net"):
            return 0.0
        coupled = complement_net(a["net"])
        if coupled is None:
            return 0.0
        if ctx.ctype in ("diff_pair_gap", "length", "skew") and ctx.board and coupled in ctx.board.nets:
            return 1.0
        return 1.0 if b is not None and b.get("net") == coupled else 0.0
    if item is None:
        return 0.0
    vals = [ev(a, ctx) for a in args]
    arg = vals[0] if vals and isinstance(vals[0], str) else ""
    if f == "isplated":
        return 1.0 if (item.get("type") == "Via" or (item.get("type") == "Pad" and item.get("pad_type") == "Through-hole")) else 0.0
    if f == "indiffpair":
        net = item.get("net") or ""
        base = diff_base(net)
        if base is None or ctx.board is None or complement_net(net) not in ctx.board.nets:
            return 0.0
        if fnmatch.fnmatchcase(base, arg) or (base.endswith("_") and fnmatch.fnmatchcase(base[:-1], arg)):
            return 1.0
        return 0.0
    if f in ("hasnetclass", "hasexactnetclass"):
        nc = item.get("netclass")
        if nc is None:
            return 0.0
        if f == "hasexactnetclass":
            return 1.0 if nc == arg else 0.0
        return 1.0 if any(fnmatch.fnmatchcase(c, arg) for c in (item.get("constituents") or nc.split(","))) else 0.0
    if f in ("memberoffootprint",):
        ref, lib = item.get("ref"), item.get("lib")
        if ref is None:
            return 0.0
        if fnmatch.fnmatchcase(ref, arg) or (":" in arg and lib and fnmatch.fnmatchcase(lib, arg)):
            return 1.0
        return 0.0
    if f == "existsonlayer":
        return 1.0 if any(fnmatch.fnmatchcase(l, arg) for l in item.get("layers") or ()) else 0.0
    if f == "ismicrovia":
        return 1.0 if item.get("via_type") == "Micro" else 0.0
    if f in ("isblindvia", "isburiedvia", "isblindburiedvia"):
        return 1.0 if item.get("via_type") in ("Blind", "Buried", "Blind/buried") else 0.0
    if f in ("memberofgroup", "memberof", "memberofsheet", "memberofsheetorchildren", "fromto",
             "hascomponentclass"):
        # not known for routed copper before routing: decided like a geometric test
        return 1.0 if ctx.geometric else 0.0
    if f == "getfield":
        return (item.get("fields") or {}).get(arg, UNDEF)
    raise KeyError(f"unsupported rule function {fn}()")


def ev(node, ctx):
    k = node[0]
    if k == "num":
        return node[1]
    if k == "str":
        return node[1]
    if k == "null":
        return None
    if k == "prop":
        return _prop(ctx, node[1], node[2])
    if k == "call":
        return _call(ctx, node[1], node[2], node[3])
    if k == "not":
        return 0.0 if truth(ev(node[1], ctx)) else 1.0
    if k == "and":
        return 1.0 if truth(ev(node[1], ctx)) and truth(ev(node[2], ctx)) else 0.0
    if k == "or":
        return 1.0 if truth(ev(node[1], ctx)) or truth(ev(node[2], ctx)) else 0.0
    if k == "neg":
        v = _num(ev(node[1], ctx))
        return UNDEF if v is None else -v
    if k == "arith":
        x, y = _num(ev(node[2], ctx)), _num(ev(node[3], ctx))
        if x is None or y is None:
            return UNDEF
        return {"+": x + y, "-": x - y, "*": x * y, "/": x / y if y else UNDEF}[node[1]]
    if k == "cmp":
        op, x, y = node[1], ev(node[2], ctx), ev(node[3], ctx)
        if op in ("==", "!="):
            r = _eq(x, y)
            if r is None:
                return 0.0
            return 1.0 if (r if op == "==" else not r) else 0.0
        xn, yn = _num(x), _num(y)
        if xn is None or yn is None:
            return 0.0
        return 1.0 if {"<": xn < yn, ">": xn > yn, "<=": xn <= yn, ">=": xn >= yn}[op] else 0.0
    raise ValueError(f"bad node {node}")


def truth(v):
    if v is UNDEF or v is None:
        return False
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, str):
        return False
    return bool(v)


def diff_base(net):
    """DRC_ENGINE::MatchDpSuffix: the base name of a diff-pair net (suffix +/-, P/N,
    followed only by digits or '_'), else None."""
    for i in range(len(net) - 1, -1, -1):
        ch = net[i]
        if ch.isdigit() or ch == "_":
            continue
        if ch in "+-NP":
            return net[:i] if len(net) - i >= 1 else None
        return None
    return None


def complement_net(net):
    for i in range(len(net) - 1, -1, -1):
        ch = net[i]
        if ch.isdigit() or ch == "_":
            continue
        comp = {"+": "-", "-": "+", "N": "P", "P": "N"}.get(ch)
        if comp is None:
            return None
        return net[:i] + comp + net[i + 1:]
    return None


# ----------------------------------------------------------------------------- rules
@dataclass
class Constraint:
    type: str
    min: float | None = None
    opt: float | None = None
    max: float | None = None
    rule: str = ""
    implicit: bool = True
    severity: str | None = None
    items: tuple = ()            # disallow: the item types it names (track, via, pad, ...)

    def copy(self):
        return Constraint(self.type, self.min, self.opt, self.max, self.rule, self.implicit, self.severity, self.items)


@dataclass
class Rule:
    name: str
    condition: object            # compiled AST or None
    layers: object               # None (all) | set of layer names | callable(layer) -> bool
    constraints: list
    implicit: bool = False
    source: str = ""             # 'board', 'netclass:<name>', 'custom'
    netclass: str | None = None  # implicit netclass rules: hasExactNetclass(<netclass>)
    text: str = ""
    severity: str | None = None


def _layer_test(spec, copper):
    """A rule's (layer ...) as a predicate on layer names."""
    if not spec:
        return None
    s = spec.strip()
    low = s.lower()
    if low == "outer":
        return lambda l: l in (copper[0], copper[-1])
    if low == "inner":
        return lambda l: l in copper[1:-1]
    if "?" in s or "*" in s:
        return lambda l: fnmatch.fnmatchcase(l, s)
    return lambda l: l == s


def read_dru(path):
    """Custom rules of a .kicad_dru: [(name, condition text, layer text, constraints, severity)]."""
    text = "\n".join(ln for ln in open(path, encoding="utf-8", errors="replace").read().splitlines()
                     if not ln.lstrip().startswith("#"))
    tree = sexpr.parse("(dru " + text + ")")
    out = []
    for r in sexpr.kids(tree, "rule"):
        cons, text_values = [], []
        for c in sexpr.kids(r, "constraint"):
            ctype = c[1] if len(c) > 1 and isinstance(c[1], str) else ""
            d = Constraint(ctype, implicit=False)
            if ctype == "disallow":
                d.items = tuple(x.lower() for x in c[2:] if isinstance(x, str))
            for k in ("min", "opt", "max"):
                v = constraint_value(c, k)
                if isinstance(v, float):
                    setattr(d, k, v)
                elif v is not None:
                    text_values += unread([{"type": ctype, k: v}])
            cons.append(d)
        cond = sexpr.last_value(r, "condition", "") or ""   # KiCad keeps the last condition
        out.append(dict(name=r[1] if len(r) > 1 and isinstance(r[1], str) else "", condition=cond,
                        layer=sexpr.last_value(r, "layer", "") or "", constraints=cons,
                        severity=sexpr.last_value(r, "severity"), unread=text_values))
    return out


@dataclass
class Board:
    """What rule resolution needs to know about a board."""
    copper: list
    settings: dict
    netclasses: dict
    nets: set = field(default_factory=set)
    rules: list = field(default_factory=list)       # implicit + custom, in KiCad's order
    errors: list = field(default_factory=list)      # conditions that failed to compile
    dru_rejected: str = ""                          # why KiCad drops the .kicad_dru (no custom rules)
    unsupported: set = field(default_factory=set)   # functions met but not modelled
    ignored: dict = field(default_factory=dict)     # ctype -> floor: clearance checks the project turns off
    soft_floor: dict = field(default_factory=dict)  # ctype -> floor for a clearance whose winning custom
                                                    # rule is not error severity (constraints.rule_board)


def build(copper, settings, netclasses, nets, dru_path=None):
    """The rule list KiCad's DRC engine would build (DRC_ENGINE::loadImplicitRules + loadRules)."""
    s = settings
    b = Board(copper=list(copper), settings=dict(s), netclasses=dict(netclasses), nets=set(nets))
    board_rule = Rule("board setup constraints", None, None, [
        Constraint("track_width", min=s.get("min_track", 0.0)),
        Constraint("connection_width", min=s.get("min_conn", 0.0)),
        Constraint("hole_size", min=s.get("min_drill", 0.0)),
        Constraint("annular_width", min=s.get("min_annular", 0.0)),
        Constraint("via_diameter", min=s.get("min_via", 0.0)),
        Constraint("hole_to_hole", min=s.get("hole_to_hole", 0.0)),
        Constraint("hole_clearance", min=s.get("hole_clearance", 0.0)),
        Constraint("edge_clearance", min=s.get("edge_clearance", 0.0)),
    ], implicit=True, source="board")
    uvia_rule = Rule("board setup constraints micro-via", compile_condition("A.Via_Type == 'Micro'"), None, [
        Constraint("hole_size", min=s.get("min_uvia_drill", 0.0)),
        Constraint("via_diameter", min=s.get("min_uvia", 0.0))], implicit=True, source="board")
    rules = [board_rule, uvia_rule]
    clearance_rules, specific = [], []
    for name, nc in netclasses.items():
        if nc.get("clearance") is not None:
            clearance_rules.append(Rule(f"netclass '{name}'", None, None,
                                        [Constraint("clearance", min=nc["clearance"])],
                                        implicit=True, source=f"netclass:{name}", netclass=name))
        if nc.get("track_width") is not None:
            clearance_rules.append(Rule(f"netclass '{name}'", None, None,
                                        [Constraint("track_width", min=s.get("min_track", 0.0), opt=nc["track_width"])],
                                        implicit=True, source=f"netclass:{name}", netclass=name))
        if nc.get("dp_width") is not None:
            specific.append(Rule(f"netclass '{name}' (diff pair)", compile_condition("A.inDiffPair('*')"), None,
                                 [Constraint("track_width", min=s.get("min_track", 0.0), opt=nc["dp_width"])],
                                 implicit=True, source=f"netclass:{name}", netclass=name))
        if nc.get("dp_gap") is not None:
            specific.append(Rule(f"netclass '{name}' (diff pair)", None, None,
                                 [Constraint("diff_pair_gap", min=s.get("min_clearance", 0.0), opt=nc["dp_gap"])],
                                 implicit=True, source=f"netclass:{name}", netclass=name))
            if nc.get("clearance") is not None and nc["dp_gap"] < nc["clearance"]:
                # measured on KiCad 10.0.7 (aifryz sensor-hub, Default gap 0.09 < clearance 0.2): two
                # coupled tracks 0.093 mm apart pass, a pad of one net 0.093 mm from a track of the
                # other is a 0.2 mm netclass violation, so the narrower gap holds between tracks
                # and vias only
                specific.append(Rule(f"netclass '{name}' (diff pair)",
                                     compile_condition("AB.isCoupledDiffPair() && A.Type != 'Pad' && B.Type != 'Pad'"),
                                     None, [Constraint("clearance", min=nc["dp_gap"])],
                                     implicit=True, source=f"netclass:{name}", netclass=name))
        if nc.get("via_diameter") is not None:
            specific.append(Rule(f"netclass '{name}'", compile_condition("A.Via_Type != 'Micro'"), None,
                                 [Constraint("via_diameter", min=s.get("min_via", 0.0), opt=nc["via_diameter"])],
                                 implicit=True, source=f"netclass:{name}", netclass=name))
        if nc.get("via_drill") is not None:
            specific.append(Rule(f"netclass '{name}'", compile_condition("A.Via_Type != 'Micro'"), None,
                                 [Constraint("hole_size", min=s.get("min_drill", 0.0), opt=nc["via_drill"])],
                                 implicit=True, source=f"netclass:{name}", netclass=name))
        if nc.get("uvia_diameter") is not None:
            specific.append(Rule(f"netclass '{name}' (uvia)", compile_condition("A.Via_Type == 'Micro'"), None,
                                 [Constraint("via_diameter", min=nc["uvia_diameter"])],
                                 implicit=True, source=f"netclass:{name}", netclass=name))
        if nc.get("uvia_drill") is not None:
            specific.append(Rule(f"netclass '{name}' (uvia)", compile_condition("A.Via_Type == 'Micro'"), None,
                                 [Constraint("hole_size", min=s.get("min_uvia_drill", 0.0), opt=nc["uvia_drill"])],
                                 implicit=True, source=f"netclass:{name}", netclass=name))
    clearance_rules.sort(key=lambda r: r.constraints[0].min if r.constraints[0].min is not None else 0.0)
    rules += clearance_rules + specific
    if dru_path:
        # KiCad drops the whole file on any parse error and its DRC runs with net-class and
        # board rules only (drc-rule-language-reference.md); route against what it checks
        from haslam.board.dru_check import rejection
        b.dru_rejected = rejection(dru_path, Path(dru_path).with_suffix(".kicad_pcb")) or ""
        if b.dru_rejected:
            print(f"warning: KiCad drops this rules file ({b.dru_rejected}); routing with net-class "
                  f"and board rules only, as KiCad's DRC will", file=sys.stderr, flush=True)
    if dru_path and not b.dru_rejected:
        for r in read_dru(dru_path):
            try:
                cond = compile_condition(r["condition"])
            except ValueError as e:
                b.errors.append(f"{r['name']}: {e}")
                cond = ("str", "")  # a condition KiCad itself would reject never matches
            if r["unread"]:
                print(f"warning: rule '{r['name']}': cannot evaluate {', '.join(r['unread'])}; routing without "
                      "this limit, which KiCad's DRC applies", file=sys.stderr, flush=True)
            rules.append(Rule(r["name"], cond, _layer_test(r["layer"], copper), r["constraints"],
                              implicit=False, source="custom", text=r["condition"], severity=r["severity"]))
    b.rules = rules
    return b


def _non_copper(item):
    return item is not None and (not item.get("copper", True) or item.get("type") == "Rule Area")


def _matches_layer(rule, layer):
    if rule.layers is None or layer is None:
        return True
    return bool(rule.layers(layer))


NON_ERROR = ("ignore", "warning", "info", "exclusion")   # severities haslambench does not count as errors


def evaluate(board, ctype, a, b=None, layer=None, geometric=False, custom=True):
    """EvalRules(ctype, a, b, layer): the winning Constraint (min/opt/max in mm).
    custom=False: as if the board had no .kicad_dru rules."""
    s = board.settings
    a_nc, b_nc = _non_copper(a), _non_copper(b)
    out = Constraint(ctype)
    if ctype in ("clearance", "hole_clearance"):
        oa = a.get("override") if a is not None and a.get("connected") and not b_nc else None
        ob = b.get("override") if b is not None and b.get("connected") and not a_nc else None
        if oa is not None or ob is not None:
            val = max(v for v in (oa, ob) if v is not None)
            # an override of zero or less is no override: KiCad falls through to the net class
            # (ubertooth U3's thermal vias, pad clearance -0.099 mm: KiCad 10.0.7 requires the
            # 0.2 mm class clearance, the port had floored -0.099 at the board minimum, 0.128)
            if val > 0:
                floor = s.get("min_clearance", 0.0) if ctype == "clearance" else s.get("hole_clearance", 0.0)
                out.min, out.rule = max(val, floor), "local override"
                return out
    winner = None
    always, by_fact = _by_type(board, ctype)
    order = always
    if by_fact:
        named = {i for f in (*_facts(a), *_facts(b)) for i in by_fact.get(f, ())}
        if named:
            order = sorted(named.union(always))
    for i in order:
        rule = board.rules[i]
        if not custom and rule.source == "custom":
            continue
        for c in rule.constraints:
            if c.type != ctype:
                continue
            if ctype == "clearance" and (a_nc or b_nc):
                continue  # clearance rules apply only between copper items
            if rule.implicit and rule.netclass is not None:
                ok_a = a is not None and a.get("connected") and a.get("netclass") == rule.netclass
                ok_b = b is not None and b.get("connected") and b.get("netclass") == rule.netclass
                if not (ok_a or ok_b):
                    continue
            if not _matches_layer(rule, layer):
                continue
            if ctype == "hole_to_hole" and not (a.get("drilled") or (b is not None and b.get("drilled"))):
                continue
            if rule.condition is not None and not _cond_memo(board, i, rule, ctype, a, b, layer, geometric):
                continue
            if c.min is not None:
                out.min = c.min
            if c.opt is not None:
                out.opt = c.opt
            if c.max is not None:
                out.max = c.max
            out.rule, out.implicit, out.severity = rule.name, rule.implicit, rule.severity
            winner = rule
    if ctype in CLEARANCE_TYPES and out.min is not None:
        out.min = min(out.min, 100.0)
    if winner is not None and not winner.implicit:
        return out
    if ctype == "clearance":
        clr = out.min or 0.0
        for it in (a, b):
            if it is not None and it.get("connected") and it.get("local") is not None and it["local"] > clr:
                clr, out.rule = it["local"], "local clearance"
        if not a_nc and not b_nc and clr < s.get("min_clearance", 0.0):
            clr, out.rule = s.get("min_clearance", 0.0), "board minimum"
        out.min = clr
    elif ctype == "diff_pair_gap":
        if (out.min or 0.0) < s.get("min_clearance", 0.0):
            out.min, out.rule = s.get("min_clearance", 0.0), "board minimum"
    return out


# ----------------------------------------------------------------------------- guards
# Resolving one pair walks every rule with a constraint of the type asked, and a board's custom rules can be
# a thousand long chains (net-by-net creepage: "(A.NetName == 'x' && (B.NetName == 'y' || ...)) || (B.NetName
# == 'x' && ...)"), asked for every pair of routing classes per layer (constraints.plan). Most of those
# conditions can only hold when one of the two items has a named net or net class. A condition's guard is a
# set of such facts, one of which must hold for it to be true: an equality of a net name or net class with a
# literal, hasNetclass / hasExactNetclass of a literal; an "and" is guarded by either side's guard, an "or"
# by the union of all of its sides' guards. The board indexes its rules by guard facts; a resolution then
# evaluates only the unguarded rules and those an item's own facts name, with the whole condition as before,
# so the result is exactly that of evaluating every rule. Facts ignore the A/B side, because both orders are
# tried (_cond). A condition calling a function `_call` does not model raises when it is reached, and that
# decides the rule (assumed to match on the strict pass), so such a condition gets no guard.
_NET_PROPS = {"net", "netname"}
_NC_PROPS = {"netclass"}


def _lit_wild(s):
    return any(ch in s for ch in "*?[")


def _atom_guard(node):
    if node[0] == "cmp" and node[1] == "==":
        for x, y in ((node[2], node[3]), (node[3], node[2])):
            if x[0] == "prop" and y[0] == "str" and not _lit_wild(y[1]):
                attr = x[2].lower()
                if attr in _NET_PROPS:
                    return {("net", y[1].lower())}
                if attr in _NC_PROPS:
                    return {("ncl", y[1].lower())}
        return None
    if node[0] == "call" and len(node[3]) == 1 and node[3][0][0] == "str" and not _lit_wild(node[3][0][1]):
        f = node[2].lower()
        if f == "hasnetclass":
            return {("nc", node[3][0][1])}
        if f == "hasexactnetclass":
            return {("ncx", node[3][0][1])}
    return None


def _guard(node):
    """A set of facts (_facts) one of which holds whenever `node` is true, or None when there is none."""
    k = node[0]
    if k == "and":
        gs = [g for g in (_guard(node[1]), _guard(node[2])) if g is not None]
        return min(gs, key=len) if gs else None
    if k == "or":
        x, y = _guard(node[1]), _guard(node[2])
        return None if x is None or y is None else x | y
    return _atom_guard(node)


def _calls_unknown(node):
    if not isinstance(node, tuple) or not node:
        return False
    if node[0] == "call" and node[2].lower() not in _KNOWN_FNS:
        return True
    return any(_calls_unknown(x) for x in node[1:] if isinstance(x, (tuple, list)))


_KNOWN_FNS = GEOMETRIC | {"iscoupleddiffpair", "isplated", "indiffpair", "hasnetclass", "hasexactnetclass",
                          "memberoffootprint", "existsonlayer", "ismicrovia", "isblindvia", "isburiedvia",
                          "isblindburiedvia", "memberofgroup", "memberof", "memberofsheet",
                          "memberofsheetorchildren", "fromto", "hascomponentclass", "getfield"}


def _facts(item):
    """The guard facts that hold for `item` (as A or as B)."""
    if item is None:
        return ()
    out = []
    net = item.get("net")
    if isinstance(net, str):
        out.append(("net", net.lower()))
    nc = item.get("netclass")
    if isinstance(nc, str):
        cons = item.get("constituents") or nc.split(",")
        out += [("nc", c) for c in cons] + [("ncl", c.lower()) for c in cons]
        out += [("ncl", nc.lower()), ("ncx", nc)]
        if item.get("connected"):
            out.append(("implicit", nc))
    return out


def _by_type(board, ctype):
    """(the rules with a `ctype` constraint that every resolution walks, {guard fact: those it walks only
    when an item has the fact}), as rule indices, cached on the board for its current rule list."""
    sig = (id(board.rules), len(board.rules))
    cache = board.__dict__.get("_guard_index")
    if cache is None or cache[0] != sig:
        cache = board.__dict__["_guard_index"] = (sig, {})
    got = cache[1].get(ctype)
    if got is None:
        always, by_fact = [], {}
        for i, rule in enumerate(board.rules):
            if not any(c.type == ctype for c in rule.constraints):
                continue
            g = None
            if rule.condition is not None and not _calls_unknown(rule.condition):
                g = _guard(rule.condition)
            if rule.implicit and rule.netclass is not None:
                # a net class's implicit rule applies only when one of the items is a connected item of the
                # class (evaluate): one fact, whatever its condition's own guard
                g = {("implicit", rule.netclass)}
            if g is None:
                always.append(i)
            else:
                for f in g:
                    by_fact.setdefault(f, []).append(i)
        got = cache[1][ctype] = (always, by_fact)
    return got


# ----------------------------------------------------------------------------- memo
# A condition reads a few properties of its items (net, net class, type, ...) and maybe the layer, the
# pass (geometric) or the constraint type; its value for a pair is a function of exactly those. Routing
# classes share their net classes, and pairs repeat across layers, widths and item kinds, so the value is
# memoized per rule on those reads (`_reads`): a hasNetclass chain of a hundred classes is evaluated once
# per pair of net-class values, not once per resolution. A condition that calls a function `_call` does
# not model is not memoized (its error is recorded as before).
_FN_READS = {"isplated": ("type", "pad_type"), "indiffpair": ("net",), "iscoupleddiffpair": ("net",),
             "hasnetclass": ("netclass", "constituents"), "hasexactnetclass": ("netclass",),
             "memberoffootprint": ("ref", "lib"), "existsonlayer": ("layers",), "ismicrovia": ("via_type",),
             "isblindvia": ("via_type",), "isburiedvia": ("via_type",), "isblindburiedvia": ("via_type",),
             "getfield": ("fields",)}
_FN_GEOMETRIC = GEOMETRIC | {"memberofgroup", "memberof", "memberofsheet", "memberofsheetorchildren", "fromto",
                             "hascomponentclass"}


def _reads(node, out):
    """Add to `out` what `node` reads: item keys, and 'layer' / 'geometric' / 'ctype'. False when it calls a
    function `_call` does not model."""
    if not isinstance(node, tuple) or not node:
        return True
    k = node[0]
    if k == "prop":
        key = _PROPS.get(node[2].lower(), node[2].lower())
        if key == "layer":
            out.add(("ctx", "layer"))
        else:
            out.add(("item", key))
            if key == "netclass":
                out.add(("item", "constituents"))
        return True
    if k == "call":
        f = node[2].lower()
        if f in _FN_GEOMETRIC:
            out.add(("ctx", "geometric"))
        elif f in _FN_READS:
            out.update(("item", x) for x in _FN_READS[f])
            if f == "iscoupleddiffpair":
                out.add(("ctx", "ctype"))
        else:
            return False
        return all(_reads(x, out) for x in node[3])
    return all(_reads(x, out) for x in node[1:] if isinstance(x, tuple))


_NONE = ("<no item>",)


def _memo_of(board, i, rule):
    """(item keys, ctx reads, memo dict) for rule i, or None when its condition is not memoized."""
    cache = board.__dict__.setdefault("_cond_memo", {})
    sig = (id(board.rules), len(board.rules))
    if cache.get("sig") != sig:
        cache.clear()
        cache["sig"] = sig
    got = cache.get(i)
    if got is None:
        reads = set()
        ok = _reads(rule.condition, reads)
        got = cache[i] = (tuple(sorted(k for t, k in reads if t == "item")),
                          tuple(sorted(k for t, k in reads if t == "ctx")), {}) if ok else False
    return got or None


def _proj(item, keys):
    return _NONE if item is None else tuple(_freeze(item.get(k)) for k in keys)


def _freeze(v):
    if isinstance(v, dict):
        return tuple(sorted((k, _freeze(x)) for k, x in v.items()))
    if isinstance(v, (list, tuple)):
        return tuple(_freeze(x) for x in v)
    if isinstance(v, (set, frozenset)):
        return tuple(sorted((_freeze(x) for x in v), key=repr))
    return v


def _cond_memo(board, i, rule, ctype, a, b, layer, geometric):
    """_cond for rule i (its index on the board), memoized on what its condition reads."""
    m = _memo_of(board, i, rule)
    if m is None:
        return _cond(board, rule, ctype, a, b, layer, geometric)
    keys, ctx, memo = m
    ctxv = dict(layer=layer, geometric=geometric, ctype=ctype)
    key = (_proj(a, keys), _proj(b, keys), tuple(ctxv[c] for c in ctx))
    got = memo.get(key)
    if got is None:
        got = memo[key] = _cond(board, rule, ctype, a, b, layer, geometric)
    return got


def _cond(board, rule, ctype, a, b, layer, geometric):
    try:
        if truth(ev(rule.condition, Ctx(a, b, layer, ctype, geometric, board))):
            return True
        if b is not None and truth(ev(rule.condition, Ctx(b, a, layer, ctype, geometric, board))):
            return True
    except KeyError as e:
        board.unsupported.add(str(e))
        return geometric  # unknown function: assume it matches only on the strict pass
    return False


def disallowed(board, item, layer, kind=None):
    """True when a custom (constraint disallow ...) rule matching `item` on `layer` names its type (`kind`,
    default the item's type in lower case): KiCad's items_not_allowed. Geometric conditions are read as not
    matching (an area-limited disallow is the rule areas' business)."""
    kind = (kind or str(item.get("type", ""))).lower()
    return any(rule.source == "custom" and any(c.type == "disallow" and kind in c.items for c in rule.constraints)
               and matches_item(board, rule, "disallow", item, layer) for rule in board.rules)


def matches_item(board, rule, ctype, item, layer):
    """Whether `rule` applies to `item` alone on `layer`, its geometric conditions read as not matching."""
    return bool(_matches_layer(rule, layer)
                and (rule.condition is None or _cond(board, rule, ctype, item, None, layer, False)))


def in_area(node):
    """Whether a compiled condition asks where an item is (GEOMETRIC functions): it holds in part of the board only."""
    return isinstance(node, tuple) and bool(node) and (
        (node[0] == "call" and node[2].lower() in GEOMETRIC) or
        any(in_area(x) for part in node[1:] for x in (part if isinstance(part, list) else (part,))))


def physical(board, ctype, a, b=None, layer=None):
    """The minimum of the custom `ctype` rules (physical_clearance, physical_hole_clearance) between two items, 0.0
    without one. KiCad tests them beside the electrical clearance, whatever the nets, and reports them as clearance /
    hole_clearance. An area's rule is read as not matching: over the whole board it would ask for more than KiCad does."""
    if not any(_by_type(board, ctype)):
        return 0.0
    c = evaluate(board, ctype, a, b, layer, geometric=False)
    if c.severity is not None and str(c.severity).lower() in NON_ERROR:
        return 0.0
    return c.min or 0.0


def strictest(board, ctype, a, b=None, layer=None):
    """The tighter of evaluate(geometric=False) and evaluate(geometric=True): the larger
    minimum and the smaller maximum. A custom rule that is not error severity does not bind
    (_soften)."""
    c0 = _soften(board, evaluate(board, ctype, a, b, layer, geometric=False), ctype, a, b, layer, False)
    c1 = _soften(board, evaluate(board, ctype, a, b, layer, geometric=True), ctype, a, b, layer, True)
    out = c0.copy()
    if c1.min is not None and (out.min is None or c1.min > out.min):
        out.min, out.rule = c1.min, c1.rule + " (inside its area)"
    if c1.max is not None and (out.max is None or c1.max < out.max):
        out.max = c1.max
    # a clearance check the board's project turns off (rule severity ignore/warning/...):
    # KiCad's DRC reports nothing of that type, so only the floor holds (Board.ignored)
    floor = (getattr(board, "ignored", None) or {}).get(ctype)
    if floor is not None and out.min is not None and out.min > floor:
        out.min, out.rule = floor, f"{ctype} not checked on this board (floor {floor} mm)"
    return out


def _soften(board, c, ctype, a, b, layer, geometric):
    """A winning custom rule with (severity ignore|warning|exclusion): KiCad still lets it
    override earlier rules but reports no error for it, so its limit must not bind the router
    (drc-rule-language-reference.md, Severity). A clearance keeps only the floor kept for a
    clearance check the project turns off (Board.soft_floor, as Board.ignored); any other
    constraint falls back to the net-class and board-setup limits."""
    if c.implicit or c.severity is None or str(c.severity).lower() not in NON_ERROR:
        return c
    why = f"{c.rule} (severity {c.severity}"
    floor = (getattr(board, "soft_floor", None) or {}).get(ctype)
    if floor is not None:
        if c.min is not None and c.min > floor:
            c.min, c.rule = floor, why + f": floor {floor} mm)"
        return c
    base = evaluate(board, ctype, a, b, layer, geometric, custom=False)
    c.min = None if c.min is None or base.min is None else min(c.min, base.min)
    c.max = None if c.max is None or base.max is None else max(c.max, base.max)
    c.rule = why + ": board and net-class limits)"
    return c
