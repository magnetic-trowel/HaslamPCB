# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.settings: a run's --set reaches every module that declares the key, whichever options dict reaches it.

The bug class this guards: a module merging its defaults with the dict its caller built (`{**DEFAULTS, **opts}`) sees
only what that caller copied in, so a key the user set is dropped on the way (pdist-pd2: --set width_drop=1 reached
the placer and never the routing plan; window re-routes never saw bridge.* keys)."""
import json
import pathlib
import re

import pytest

from haslam import settings as S
from haslam.route import constraints as CN

SRC = pathlib.Path(S.__file__).resolve().parent


@pytest.fixture
def run(monkeypatch):
    """Set a run's overrides the way a command line does, undone after the test."""
    monkeypatch.delenv(S.ENV, raising=False)

    def use(*pairs):
        monkeypatch.setenv(S.ENV, json.dumps(S.parse(pairs)))
    return use


def test_keys_are_checked_against_the_modules_that_declare_them():
    assert S.qualify("width_role_floor") == "width_role_floor"          # a limit
    assert S.qualify("limits.width_role_floor") == "width_role_floor"   # the same, named in full
    assert S.qualify("neckdown") == "bridge.neckdown"                   # one module declares it
    assert S.qualify("window_rounds") == "stages.window_rounds"
    for bad in ("width_role_flor", "bridge.width_role_flor", "nosuch.neckdown", ".neckdown", "limits.neckdown"):
        with pytest.raises(S.SettingError):
            S.qualify(bad)
    with pytest.raises(S.SettingError):
        S.parse(["neckdown"])                                            # no '='


def test_a_name_several_modules_use_differently_must_be_named_in_full():
    with pytest.raises(S.SettingError, match="bridge.passes or incremental.passes or taut.passes"):
        S.qualify("passes")
    with pytest.raises(S.SettingError, match="limits.ball_escapes or bridge.ball_escapes"):
        S.qualify("ball_escapes")
    assert S.qualify("bridge.passes") == "bridge.passes"


def test_a_typo_gets_the_nearest_keys():
    with pytest.raises(S.SettingError, match="did you mean bridge.neckdown"):
        S.qualify("neckdwon")


@pytest.mark.parametrize("pair", ["bridge.neckdown=yes", "bridge.rounds=fast", "width_role_floor=[1]"])
def test_a_value_must_fit_the_declared_type(pair):
    with pytest.raises(S.SettingError):
        S.parse([pair])


def test_values_that_fit():
    assert S.parse(["bridge.neckdown=true", "bridge.rounds=auto", "bridge.rounds=7", "limits.pad_entry=centre"]) == {
        "bridge.neckdown": True, "bridge.rounds": 7, "pad_entry": "centre"}


def test_a_list_takes_commas_or_json(run):
    """finish reads tuple(parts): a plain "tails,taut" became the letters t, a, i, ... and the whole finish was skipped."""
    from haslam.route import bridge, finish
    want = ["tails", "taut", "balance"]
    for pair in ("finish.parts=tails,taut,balance", 'finish.parts=["tails", "taut", "balance"]', "finish.parts=tails, taut,balance"):
        assert S.parse([pair]) == {"finish.parts": want}
    assert S.parse(["critical.kinds=cell"]) == {"critical.kinds": ["cell"]}
    assert S.parse(["pad_balance.sizes=0402,0603"]) == {"pad_balance.sizes": ["0402", "0603"]}
    assert S.parse(["power_copper.ladder=3,1.5"]) == {"power_copper.ladder": [3, 1.5]}
    run("finish.parts=tails,taut")
    assert tuple(S.merge("finish", finish.DEFAULTS)["parts"]) == ("tails", "taut")
    run("bridge.finish_parts=tails,taut")               # declared None: the reader splits it
    assert bridge.finish_parts(S.merge("bridge", bridge.DEFAULT_OPTS, dict(finish=True))) == ["tails", "taut"]


@pytest.mark.parametrize("pair", ["finish.parts=3", "finish.parts=true", 'finish.parts={"tails": 1}', "power_copper.ladder=3,wide"])
def test_a_list_refuses_what_is_none(pair):
    with pytest.raises(S.SettingError, match="list"):
        S.parse([pair])


def test_a_shared_fact_set_once_reaches_every_copy(run):
    run("operating=facts.json")
    for ns in ("", "finish", "power_copper", "taut"):
        assert S.overrides(ns)["operating"] == "facts.json"
    run("operating=facts.json", "power_copper.operating=pc.json")       # a module's own setting wins over the owner's
    assert S.overrides("power_copper")["operating"] == "pc.json" and S.overrides("taut")["operating"] == "facts.json"
    run("tighten=false")
    assert S.overrides("critical")["tighten"] is False and S.overrides("critical_taut")["tighten"] is False


def test_a_qualified_key_reaches_its_module_only(run):
    run("bridge.passes=7", "limits.ball_escapes=0")
    assert S.overrides("bridge") == {"passes": 7}
    assert "passes" not in S.overrides("incremental") and "passes" not in S.overrides("taut")
    assert S.overrides("")["ball_escapes"] == 0 and "ball_escapes" not in S.overrides("bridge")


def test_every_name_several_modules_declare_is_classified():
    """A new duplicate name fails here until it is called one fact (SHARED, with the owner to set it at) or different
    settings (DISTINCT, always named in full): it can never quietly become ambiguous."""
    import collections
    seen = collections.defaultdict(list)
    for ns in S.REGISTRY:
        for k in S.declared(ns):
            seen[k].append(ns)
    dup = {k for k, v in seen.items() if len(v) > 1}
    classified = set(S.SHARED) | set(S.DISTINCT)
    assert dup == classified, dict(unclassified=sorted(dup - classified), no_longer_duplicate=sorted(classified - dup))
    for k, owner in S.SHARED.items():
        assert owner in seen[k], (k, owner)


def test_merge_precedence(run):
    run("bridge.rounds=9")
    o = S.merge("bridge", {"rounds": 5, "passes": 0}, {"rounds": 3, "passes": 2})
    assert o == {"rounds": 9, "passes": 2}                               # run > caller's dict > default
    with pytest.raises(KeyError):
        S.merge("not_registered", {}, {})


def test_setting_reads_the_run_before_project_and_dict(run, tmp_path):
    b = tmp_path / "b.kicad_pcb"
    b.write_text("")
    b.with_suffix(".kicad_pro").write_text(json.dumps({"text_variables": {"HASLAM_WIDTH_ROLE_FLOOR": "1.2"}}))
    assert CN.setting("width_role_floor", b, {"width_role_floor": 2.0}) == 1.2      # project > dict, no run setting
    S._NOTICES.clear()
    run("width_role_floor=1.5")
    assert CN.setting("width_role_floor", b, {"width_role_floor": 2.0}) == 1.5      # the run's --set wins ...
    (n,) = S.notices()                                                                # ... and says so
    assert n["code"] == "setting_overrides_kicad_project" and "HASLAM_WIDTH_ROLE_FLOOR=1.2" in n["message"]
    assert CN.setting("width_role_floor", None, None) == 1.5                         # a caller handed nothing still sees it
    S._NOTICES.clear()


def test_a_net_wider_than_its_kicad_class_is_reported(run):
    S._NOTICES.clear()
    run("width_role_floor=2")
    CN._width_notice("+5V", "F.Cu", "Default", 0.25, 0.5, None, {})
    (n,) = S.notices()
    assert n["code"] == "setting_overrides_kicad_net_class" and "width_role_floor=2" in n["message"]
    assert n["severity"] == "info" and n["objects"] == ["+5V"]
    S._NOTICES.clear()


def test_a_fresh_dict_cannot_drop_a_run_setting(run):
    # the joint stages build the window re-route's options by hand (keep, passes); a bridge setting of the run reaches it
    from haslam.route import bridge
    run("bridge.neckdown=true")
    o = S.merge("incremental", {**bridge.DEFAULT_OPTS}, {"keep": True, "passes": 3})
    o.update({k: v for k, v in S.overrides("bridge").items()})
    assert o["neckdown"] is True


def test_stages_read_their_keys_from_the_run(run, tmp_path):
    from haslam.joint.stages import HaslamStages
    b = tmp_path / "in.kicad_pcb"
    b.write_text('(kicad_pcb (version 20240108) (generator "test"))\n')
    run("window_rounds=7")
    st = HaslamStages(b, tmp_path / "wd", opts={"keep": True})
    assert st.opts["window_rounds"] == 7 and st.opts["keep"] is True


def test_use_exports_for_child_processes(monkeypatch):
    import os
    import subprocess
    import sys
    monkeypatch.delenv(S.ENV, raising=False)
    S.use(["bridge.neckdown=1", "width_role_floor=1.5"])
    out = subprocess.run([sys.executable, "-c", "from haslam import settings as S; import json;"
                          "print(json.dumps([S.overrides('bridge'), S.overrides('')]))"],
                         capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=str(SRC.parent)), check=True)
    assert json.loads(out.stdout) == [{"neckdown": 1}, {"width_role_floor": 1.5}]
    monkeypatch.delenv(S.ENV, raising=False)


def test_shell_entry_point_validates(capsys):
    assert S.main(["bridge.neckdown=1"]) == 0
    assert json.loads(capsys.readouterr().out) == {"bridge.neckdown": 1}
    assert S.main(["bridge.necdown=1"]) == 2


def test_no_module_merges_its_defaults_by_hand():
    """Every options merge goes through haslam.settings.merge: a raw `{**DEFAULTS, **opts}` (or dict(DEFAULTS, ...))
    would see only what its caller copied in, and a run's --set could be lost on the way again."""
    raw = re.compile(r"\{\*\*\s*(?:[A-Za-z_]+\.)?[A-Z_]*DEFAULT[A-Z_]*\b|\bdict\(\s*(?:[A-Za-z_]+\.)?[A-Z_]*DEFAULT[A-Z_]*\s*[,)]")
    hits = []
    for f in sorted(SRC.rglob("*.py")):
        if f.name == "settings.py":
            continue
        for i, line in enumerate(f.read_text().splitlines(), 1):
            if raw.search(line) and "settings.merge" not in line:
                hits.append(f"{f.relative_to(SRC)}:{i}: {line.strip()}")
    # settings.merge's own first argument is fine ({**BR.DEFAULT_OPTS, **DEFAULTS} inside a merge call)
    hits = [h for h in hits if "_settings.merge(" not in h]
    assert not hits, "merge options with haslam.settings.merge, not by hand:\n" + "\n".join(hits)


def test_a_key_declared_none_has_no_hidden_fallback():
    """A merged options dict always holds every declared key, so `opts.get("k", fallback)` never reaches its fallback
    when k is declared None: it gets None (repair's router_grace did, then crashed on None + seconds). Read such a
    key as `opts.get("k")` and resolve None where it is used."""
    none_keys = {k for ns in S.REGISTRY if isinstance(S.declared(ns), dict)
                 for k, v in S.declared(ns).items() if v is None}
    get = re.compile(r'\.get\(\s*"(\w+)"\s*,\s*([^)]+)\)')
    hits = []
    for f in sorted(SRC.rglob("*.py")):
        for i, line in enumerate(f.read_text().splitlines(), 1):
            for m in get.finditer(line):
                if m.group(1) in none_keys and m.group(2).strip() != "None" and "opts" in line[:m.start()][-12:]:
                    hits.append(f"{f.relative_to(SRC)}:{i}: {line.strip()}")
    assert not hits, "these fallbacks never apply (the key is declared None):\n" + "\n".join(hits)


def test_every_options_defaults_dict_is_registered():
    """A module whose defaults dict meets an options dict is in settings.REGISTRY under its own name, and every
    namespace a merge names is registered (merge raises otherwise; this finds it before a run does). Modules whose
    defaults are keyword-argument defaults (no options dict) are not settings: power_repair."""
    by_mod = {m: (ns, attr) for ns, (m, attr) in S.REGISTRY.items()}
    problems = []
    for f in sorted(SRC.rglob("*.py")):
        src = f.read_text()
        mod = "haslam." + ".".join(f.relative_to(SRC).with_suffix("").parts)
        for ns in re.findall(r'_settings\.merge\("([a-z_]*)"', src):
            if ns not in S.REGISTRY:
                problems.append(f"{mod}: merges unregistered namespace {ns!r}")
        for name in re.findall(r"^([A-Z_]*DEFAULT[A-Z_]*) = dict\(", src, re.M):
            meets_opts = re.search(rf"\b{name}\b[^\n]*\bopts\b|\bopts\b[^\n]*\b{name}\b", src)
            if meets_opts and by_mod.get(mod, (None, None))[1] != name:
                problems.append(f"{mod}.{name}: meets an options dict but is not registered")
    assert not problems, problems


@pytest.mark.parametrize("argv", [
    ["run", "in.kicad_pcb", "out.kicad_pcb", "--set", "bridge.necdown=1"],
    ["run", "in.kicad_pcb", "out.kicad_pcb", "--set", "width_dropp=1"],
])
def test_joint_cli_refuses_an_unknown_setting(argv, tmp_path, monkeypatch, capsys):
    from haslam.joint import cli
    monkeypatch.delenv(S.ENV, raising=False)
    monkeypatch.chdir(tmp_path)
    assert cli.main(argv + ["--report", str(tmp_path / "r.json")]) == 2
    assert json.loads((tmp_path / "r.json").read_text())["status"] == "error"


def test_route_cli_refuses_an_unknown_setting(tmp_path, monkeypatch):
    from haslam.route import cli
    monkeypatch.delenv(S.ENV, raising=False)
    rc = cli.main(["route", str(tmp_path / "in.kicad_pcb"), str(tmp_path / "out.kicad_pcb"), "--set", "neckdwon=1",
                   "--report", str(tmp_path / "r.json")])
    assert rc == 2 and "neckdwon" in json.loads((tmp_path / "r.json").read_text())["error"]


def test_copper_and_elastic_run_overrides(run, monkeypatch):
    from haslam.elastic.grounds import grid, plane
    from haslam.elastic import outline
    from haslam.route import power_copper
    run("power_copper.optimization=limits.json", "ground_grid.pitch=4", "ground_plane.hop=7",
        "ground_plane.price=phys", "elastic_outline.margin=3.5")
    assert S.merge("power_copper", power_copper.DEFAULTS)["optimization"] == "limits.json"
    assert grid.parse("pitch=9")["pitch"] == grid.Scheme(None, 8, {}).cfg["pitch"] == 4
    pl = plane.Plane(None, None, {"hop": "20"})
    assert pl.via_cost == 7 and pl.p["iso"] == 1
    monkeypatch.setattr(outline, "intent_board", lambda _: ({"margin": 1}, []))
    assert outline.policy(None)[1]["margin"] == 3.5
