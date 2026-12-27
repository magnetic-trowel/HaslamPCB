# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.board.dru_check against KiCad's own verdicts, and drift tests for KiCad updates.

Each case's `kicad_loads` was measured on KiCad 10.0.7 with haslam.board.dru_check.kicad_check
(sentinel rule on a probe board; KiCad drops the whole file on any parse error, without a
message). The static pass (vocabulary 10.0) must flag an error exactly when KiCad rejects.

Drift tests (need kicad-cli; run them after every KiCad bump):
- test_installed_kicad_has_vocabulary: a vocabulary exists for the installed major.minor
- test_kicad_verdicts_unchanged: the installed KiCad still gives every case's verdict
- test_vocabulary_still_accepted: every function and property of that vocabulary still loads
When one fails: `python -m haslam.board.dru_vocab fetch <tag>`, then `sync <src> <major.minor>
--verify`, re-measure the changed cases, and update the docs (drc-rule-language-reference).
"""
import os

import pytest

from haslam.board import dru_check, dru_vocab

MEASURED_ON = "10.0.7"
VOCAB = "10.0"

CASES = [
    ('ok', '(version 1)\n(rule "u" (constraint track_width (min 0.1mm)))', True),
    ('semicolon', '(version 1)\n(rule "u" (constraint track_width (min 0.1mm))) ; c', False),
    ('hashline', '(version 1)\n# c\n(rule "u" (constraint track_width (min 0.1mm)))', True),
    ('midhash', '(version 1)\n(rule "u" (constraint track_width (min 0.1mm))) # c', False),
    ('badconstraint', '(version 1)\n(rule "u" (constraint clearence (min 1mm)))', False),
    ('badexpr', '(version 1)\n(rule "u" (condition "A.NetName == ") (constraint clearance (min 1mm)))', False),
    ('badfunc', '(version 1)\n(rule "u" (condition "A.hasNetklass(\'X\')") (constraint clearance (min 1mm)))', False),
    ('badprop', '(version 1)\n(rule "u" (condition "A.NetNme == \'X\'") (constraint clearance (min 1mm)))', False),
    ('spaceunit', '(version 1)\n(rule "u" (constraint clearance (min 1 mm)))', True),
    ('badlayer', '(version 1)\n(rule "u" (layer "F.Cuu") (constraint clearance (min 1mm)))', False),
    ('missingparen', '(version 1)\n(rule "u" (constraint clearance (min 1mm))', False),
    ('badseverity', '(version 1)\n(rule "u" (severity warn) (constraint clearance (min 1mm)))', False),
    ('badoption', '(version 1)\n(rule "u" (constraint skew (max 1mm) (within_diff_pair)))', False),
    ('master_only', '(version 1)\n(rule "u" (constraint microvia_stack_depth (max 2)))', False),
    ('noversion', '(rule "u" (constraint track_width (min 0.1mm)))', False),
    ('time_in_clear', '(version 1)\n(rule "u" (constraint clearance (min 10ps)))', False),
    ('th_unit', '(version 1)\n(rule "u" (constraint clearance (min 10th)))', False),
    ('dup_constraint', '(version 1)\n(rule "u" (constraint clearance (min 1mm)) (constraint clearance (min 2mm)))', False),
    ('two_layers', '(version 1)\n(rule "u" (layer "F.Cu") (layer "B.Cu") (constraint clearance (min 1mm)))', False),
    ('truelit', '(version 1)\n(rule "u" (condition "A.Locked == true") (constraint clearance (min 1mm)))', False),
    ('andword', '(version 1)\n(rule "u" (condition "A.Locked and B.Locked") (constraint clearance (min 1mm)))', False),
    ('undocprop', '(version 1)\n(rule "u" (condition "A.Hole_Shape == \'x\'") (constraint clearance (min 1mm)))', True),
    ('deprecated', '(version 1)\n(rule "u" (constraint mechanical_clearance (min 1mm)))', True),
    ('disallow_bad', '(version 1)\n(rule "u" (constraint disallow trackz))', False),
    ('zone_bad', '(version 1)\n(rule "u" (constraint zone_connection thermal))', False),
    ('spokes', '(version 1)\n(rule "u" (constraint min_resolved_spokes 2))', True),
    ('assertion', '(version 1)\n(rule "u" (constraint assertion "A.Orientation == 0deg"))', True),
    ('bare_num', '(version 1)\n(rule "u" (constraint clearance (min 100000)))', False),
    ('lay_courtyard', '(version 1)\n(rule "u" (layer "F.Courtyard") (constraint clearance (min 1mm)))', True),
    ('lay_unquoted', '(version 1)\n(rule "u" (layer F.Cu) (constraint clearance (min 1mm)))', True),
    ('docexamples', '(version 1)\n(rule "DDR_CLK len" (condition "A.fromTo(\'U1-C5\',\'U2-D3\')") (constraint length (min 20mm) (max 25mm)))\n(rule "USB delay"   (condition "A.inDiffPair(\'/USB\')") (constraint length (max 500ps)))\n(rule "DQ skew"     (condition "A.fromTo(\'U1-A*\',\'U2-B*\')") (constraint skew (max 0.2mm)))\n(rule "USB intra"   (condition "A.inDiffPair(\'/USB*\')") (constraint skew (max 5ps) (within_diff_pairs)))\n(rule "Clock gap"   (condition "A.inDiffPair(\'/CLK\')") (constraint diff_pair_gap (min 0.12mm) (opt 0.15mm) (max 0.2mm)) (constraint diff_pair_uncoupled (max 3mm)))\n(rule "DP clearance" (condition "A.inDiffPair(\'*\') && !AB.isCoupledDiffPair()") (constraint clearance (min 1.5mm)))\n(rule "HS vias"     (condition "A.hasNetclass(\'HS\')") (constraint via_count (max 2)))\n(rule front_courtyard_to_edge (layer "F.Courtyard") (condition "B.Layer == \'Edge.Cuts\'") (constraint physical_clearance (min 3mm)))\n(rule "TP spacing"  (condition "A.Reference == \'TP*\' && B.Reference == \'TP*\'") (constraint courtyard_clearance (min 1.5mm)))\n', True),
    ('new2', '(version 1)\n(rule "IR:USB2-SKEW:intra"\n  (condition "A.hasNetclass(\'USB2\')")\n  (constraint skew (max 1.27mm) (within_diff_pairs)))\n(rule "IR:PWR-05:sens-sw"\n  (severity warning)\n  (condition "A.hasNetclass(\'SENSITIVE\') && B.hasNetclass(\'SW\')")\n  (constraint clearance (min 1mm)))   ; soft default, buck.md rule 4', False),
    ('mixed_ops', '(version 1)\n(rule "u" (condition "A.NetName == \'X\' || A.NetName == \'Y\' && B.NetName == \'Z\'") (constraint clearance (min 1mm)))', True),
    ('multi_good_bad', '(version 1)\n(rule "a" (constraint track_width (min 0.1mm)))\n(rule "b" (constraint clearence (min 1mm)))\n(rule "c" (constraint via_count (max 2)))', False),
    ('dangling_and', '(version 1)\n(rule "u" (condition "A.Locked &&") (constraint clearance (min 1mm)))', False),
    ('two_operands', '(version 1)\n(rule "u" (condition "A.Locked B.Locked") (constraint clearance (min 1mm)))', False),
    ('not_eq', '(version 1)\n(rule "u" (condition "!A.Locked && A.NetName != \'X\'") (constraint clearance (min 1mm)))', True),
    ('neg_val', '(version 1)\n(rule "u" (condition "A.Position_X > -5mm") (constraint clearance (min 1mm)))', True),
    ('fromto', '(version 1)\n(rule "u" (condition "A.fromTo(\'U1-C5\', \'U2-D3\')") (constraint length (max 20mm)))', True),
    ('pair_fn', '(version 1)\n(rule "u" (condition "A.inDiffPair(\'*\') && !AB.isCoupledDiffPair()") (constraint clearance (min 1.5mm)))', True),
    ('unknownprop_far', '(version 1)\n(rule "u" (condition "A.Zork == \'x\'") (constraint clearance (min 1mm)))', False),
    ('getfield', '(version 1)\n(rule "u" (condition "A.getField(\'Sim.Device\') == \'R\'") (constraint clearance (min 1mm)))', True),
    ('type_pad', '(version 1)\n(rule "u" (condition "A.Type == \'Pad\' && B.Type == \'Via\'") (constraint hole_clearance (min 0.3mm)))', True),
    # real-world forms from the board corpus, KiCad 10.0.7 verdicts
    ("chained_prop", "(version 1)\n(rule \"u\" (condition \"A.Parent.Reference == 'J1'\") (constraint edge_clearance (min 0mm)))", False),
    ("parent_alone", "(version 1)\n(rule \"u\" (condition \"A.Parent == 'J1'\") (constraint edge_clearance (min 0mm)))", True),
    ("unterminated_sq", "(version 1)\n(rule \"u\" (condition \"A.NetClass == 'Diff\") (constraint clearance (min 1mm)))", True),
    ("wildcard_layer", '(version 1)\n(rule "u" (layer "?.Silkscreen") (constraint silk_clearance (min 0.1mm)))', True),
    ("no_values", '(version 1)\n(rule "u" (constraint courtyard_clearance) (severity ignore))', True),
    ("decimal_comma", '(version 1)\n(rule "u" (constraint length (min 31,1794mm) (max 31,1796mm)))', True),
    ("bare_L", "(version 1)\n(rule \"u\" (constraint silk_clearance (min 0.1mm)) (condition \"L == 'F.Mask' || L == 'B.Mask'\"))", True),
    ("repeated_opt", '(version 1)\n(rule "u" (constraint length (min 233.7ps)(opt 235ps)(opt 235.3ps)))', True),
    # numbers and units: an expression whose only number is bare rejects the file, whatever it is compared with
    *[(f"cond {c}", f'(version 1)\n(rule "u" (condition "{c}") (constraint clearance (min 1mm)))', ok) for c, ok in [
        ("A.Width > 0", False), ("A.Width > 0mm", True), ("A.Orientation == 90", False),
        ("A.Orientation == 90deg", True), ("A.Locked == 1", False), ("A.Type == 'Track' && 1", False),
        ("A.getField('X') == 3", False), ("A.NetName == '5'", True), ("A.Width * 2 > B.Width", False),
        ("A.hasNetclass(5)", False), ("null == 1", False),
        ("A.Width > 0 && B.Width > 0", True), ("A.Width > 1+1", True), ("A.Width > -5", True),
        ("A.Width > +5", False), ("A.Width > 0.1 mm", True), ("A.Width > 0,1", False), ("A.Width > .1mm", False),
        ("foo == 'x'", False), ("A.Width == foo", False), ("A.hasNetclass()", False), ("A.fromTo('a')", False), ("L.Layer == 'F.Cu'", True),
        ("AB.NetName == 'x'", False), ("A.Origin_X > 1mm", True)]],
    *[(f"value {c}", f'(version 1)\n(rule "u" (constraint {c}))', ok) for c, ok in [
        ("track_angle (min 90)", True), ("track_angle (min 90deg)", False), ("track_angle (min 90mm)", False),
        ("track_angle (min 45) (max 135)", True), ("via_count (max 2mm)", False), ("via_count (max 1+1)", True),
        ("clearance (min 0)", False), ("clearance (min -5)", True), ("clearance (min 1deg)", True),
        ("clearance (min 1mm + 1mm)", True), ("clearance (min (1mm + 1mm) * 2)", True), ("clearance (min .5mm)", False),
        ("clearance (min 1e3mm)", False), ("clearance (min 1 1mm)", False), ("clearance (min 1,5)", False),
        ("clearance (min 1mm) (max 2deg)", False), ("length (min 1mm) (max 2ps)", False),
        ("length (min 1ps) (max 2fs)", True), ("min_resolved_spokes 5", True), ("min_resolved_spokes 2mm", False),
        ("via_dangling (max 1)", True), ("disallow", True), ('assertion "A.Width > 0"', True),
        ('assertion "A.Zork == 1mm"', True), ("assertion 2", False)]],
]
CASES += [   # forms the static pass refused (or passed) against KiCad: layer patterns and limits, the last severity,
    # unquoted conditions, spaces around a dot, escaped apostrophes
    (f"form_{k}", f'(version 1)\n(rule "u" {c} (constraint clearance (min 1mm)))', ok) for k, (c, ok) in enumerate([
        *((f'(layer "{x}")', True) for x in ("*", "F.*", "In*.Cu", "In?.Cu", "*Mask", "Edge*", "User.*", "F.C?",
                                             "In62.Cu", "User.45", "Rescue")),
        *((f'(layer "{x}")', False) for x in ("X*", "f.*", "[FB].Cu", "outer*", "In63.Cu", "In0.Cu", "User.46", "")),
        ("(layer F.*)", True), ('(layer "*") (layer F.Cu)', True), ('(layer F.Cu) (layer "*")', False),
        ('(layer "F.Cu") (layer "B.Cu")', False),
        ("(severity error) (severity warning)", True), ("(severity error) (severity warn)", False),
        ("(condition A.Locked)", True), ("(condition 'A.Locked')", True), ("(condition A.NetName=='x')", True),
        ("(condition 1mm)", True), ("(condition 1)", False), ("(condition 1.5)", False),
        ("(condition A.Locked A.Locked)", False),
        *((f'(condition "{x}")', ok) for x, ok in (
            ("A .Locked", True), ("A. Locked", True), ("A  .  Locked", True), ("A . Width > 1mm", True),
            ("A. memberOfFootprint ('U1')", True), ("AB . isCoupledDiffPair()", True), ("A..Locked", False),
            ("()", False), ("A.Locked && ()", False), ("!()", False), ("A.NetName == ()", False),
            ("(A.isPlated( ))", True), ("A.", False), ("A .", False), ("A. 1", False), ("A.Locked .x", False), ("A. Wdth", False),
            (r"A.NetName == 'a\'b'", True), (r"A.NetName == 'it\'s' || A.NetName == 'b'", True),
            (r"A.NetName == 'a\\'b'", True), (r"A.NetName == 'a\qb'", True), (r"A.NetName == '\'' && B.Lockd", False),
            (r"A\qB == 1mm", False)))])]
STATIC_WARN_ONLY: set = set()


@pytest.mark.parametrize("name,text,kicad_loads", CASES, ids=[c[0] for c in CASES])
def test_static_matches_kicad(name, text, kicad_loads):
    issues = dru_check.static_check(text, VOCAB)
    errors = [i for i in issues if i.severity == "error"]
    if name in STATIC_WARN_ONLY:
        assert not errors and any(i.severity == "warning" for i in issues)
    else:
        assert (not errors) == kicad_loads, [str(i) for i in issues]


def test_semicolon_points_at_the_comment():
    text = '(version 1)\n(rule "a"\n  (constraint clearance (min 1mm)))   ; soft\n'
    (err,) = [i for i in dru_check.static_check(text) if i.severity == "error"]
    assert (err.line, err.col) == (3, 39) and "#" in err.message


def _errors(text, vocab=VOCAB):
    return [i.message for i in dru_check.static_check(text, vocab) if i.severity == "error"]


def test_track_angle_units_follow_the_version():
    """10.0 takes bare degrees only; master (and 11.0.0-rc1, measured) takes them with and without the unit."""
    deg, bare = ('(version 1)\n(rule "u" (constraint track_angle (min 90%s)))' % u for u in ("deg", ""))
    assert "bare number of degrees" in _errors(deg)[0] and not _errors(bare)
    try:
        assert not _errors(deg, "master") and not _errors(bare, "master")
    finally:
        dru_check.use_vocab(VOCAB)


def test_what_loads_but_does_not_mean_it_is_a_warning():
    """KiCad reads these as something else than written, or haslam's readers cannot: a warning, never an error, since
    readers drop every rule of a file with an error."""
    for c in ("clearance (min 1deg)", "clearance (min 1mm + 1mm)", 'assertion "A.Width > 0"', "min_resolved_spokes 5",
              "clearance (min 10 mil)", "disallow"):
        issues = dru_check.static_check(f'(version 1)\n(rule "u" (constraint {c}))', VOCAB)
        assert issues and all(i.severity == "warning" for i in issues), c


def test_precedence_warning():
    text = "(version 1)\n(rule \"a\" (condition \"A.Locked || B.Locked && A.Locked\") (constraint clearance (min 1mm)))"
    assert any("parentheses" in i.message for i in dru_check.static_check(text))


def test_rule_spans():
    text = '(version 1)\n# x (rule "no")\n(rule "a" (constraint clearance (min 1mm)))\n(rule b (constraint via_count (max 2)))\n'
    assert [(n, l) for n, l, _ in dru_check.rule_spans(text)] == [("a", 3), ("b", 4)]


def _cli():
    try:
        from haslam.route.drc import kicad_cli
        return kicad_cli()
    except Exception:
        return None


def test_vocabulary_consistent():
    v = dru_vocab.load(VOCAB)
    assert set(dru_check.FORMS) <= set(v["constraints"])
    import re
    assert set(re.split(r",\s*(?:or\s+)?", v["units_message"])) == dru_check.UNITS
    dru_check.use_vocab(VOCAB)
    assert dru_check.UNITLESS == {"via_count", "min_resolved_spokes", "track_angle", "via_dangling", "bridged_mask"}
    assert dru_check.TIME_OK == {"length", "skew"} and dru_check.LONE_NUMBER_NEEDS_UNIT
    assert v["source_ref"] == v["verified_with"] == MEASURED_ON


def test_value_property_hint():
    text = "(version 1)\n(rule \"a\" (condition \"A.Value == '10k'\") (constraint clearance (min 1mm)))"
    assert any("getField('Value')" in i.message for i in dru_check.static_check(text, VOCAB))


@pytest.mark.skipif(not os.environ.get("HASLAM_KICAD_SRC"), reason="set HASLAM_KICAD_SRC to a KiCad checkout")
def test_vocabulary_matches_source():
    """HASLAM_KICAD_SRC=<checkout of the vocabulary's tag>: the committed file is what sync makes."""
    old = dru_vocab.load(VOCAB)
    new = dru_vocab.extract(os.environ["HASLAM_KICAD_SRC"])
    for k, rej in old.get("rejected", {}).items():
        new[k] = [n for n in new[k] if n not in rej]
    assert dru_vocab.diff(old, new) == []


needs_kicad = pytest.mark.skipif(_cli() is None, reason="kicad-cli not found")


@needs_kicad
def test_installed_kicad_has_vocabulary():
    ver = dru_check.kicad_version(_cli())
    assert dru_check.vocab_for(ver), (f"no dru vocabulary for KiCad {ver}: run python -m haslam.board.dru_vocab "
                                      f"fetch {ver}; ... sync <src> <major.minor> --verify")


@needs_kicad
def test_kicad_verdicts_unchanged():
    import concurrent.futures
    cli = _cli()
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        got = list(ex.map(lambda c: dru_check.kicad_check(c[1], cli, workers=1).accepted, CASES))
    changed = [(c[0], c[2], g) for c, g in zip(CASES, got) if c[2] != g]
    assert not changed, (f"KiCad {dru_check.kicad_version(cli)} changed verdicts vs {MEASURED_ON} "
                         f"(case, was, now): {changed}")


@needs_kicad
def test_vocabulary_still_accepted():
    cli = _cli()
    label = dru_check.vocab_for(dru_check.kicad_version(cli)) or VOCAB
    v = dru_vocab.load(label)
    again = dru_vocab.verify(v, cli)
    lost = {k: sorted(set(v[k]) - set(again[k])) for k in ("functions", "deprecated_functions", "properties")}
    assert not any(lost.values()), f"KiCad no longer accepts: {lost}"


@needs_kicad
def test_kicad_pass_finds_culprit():
    good = dru_check.kicad_check(dict((c[0], c[1]) for c in CASES)["ok"], _cli())
    assert good.accepted
    bad = dru_check.kicad_check(dict((c[0], c[1]) for c in CASES)["multi_good_bad"], _cli())
    assert not bad.accepted and bad.culprits == [("b", 3)]
    semi = dru_check.kicad_check(dict((c[0], c[1]) for c in CASES)["semicolon"], _cli())
    assert not semi.accepted and semi.outside_rules
