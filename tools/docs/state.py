#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build docs/STATE.md: what the code in this tree is (versions, default flow, switches), read from the source text.

Nothing is imported, so any Python 3.9+ runs it without haslam's dependencies.

    python3 tools/docs/state.py          # rewrite docs/STATE.md
    python3 tools/docs/state.py --check  # exit 1 if it is stale

Versions, defaults and their comments are copied from the code. A sentence about the default flow cannot be copied, so
each one in FLOW names the code that makes it true (file, regex); when that code is gone the script fails and says
which sentence to rewrite. tools/docs/tests/test_state.py runs --check.
"""
import ast
import io
import re
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "STATE.md"
SRC = "haslam/src/haslam/"
COMMENT_CHARS = 66

# (sentence, [(file, regex the file must match), ...])
FLOW = [
    ("`python -m haslam.route.cli route` (the bridge, on a placed board): feasibility check, reference planes on "
     "inner layers "
     "(`haslam.route.ref_planes`; per board: none, ground, or ground and one rail), plane and ball escapes, "
     "Freerouting, DRC repair rounds, the last mile, then the finish stage.",
     [(SRC + "route/cli.py", r"from haslam\.feasibility import gate"),
      (SRC + "route/bridge.py", r"rp = ref_planes\.pre_route\(input_path"),
      (SRC + "route/bridge.py", r"last_mile=True"),
      (SRC + "route/cli.py", r'return os\.environ\.get\("HASLAM_FINISH_KEPT"\) != "1"')]),
    ("Finish stage of the bridge: every part in `haslam.route.finish.PARTS` (see the versions table), behind a "
     "journaled KiCad DRC gate. The command line turns it on over the `bridge.finish` default below; "
     "`limits.finish_return_vias` acts only when a caller names `parts` without `return_vias`.",
     [(SRC + "route/bridge.py", r'return (?:list|_settings\.split_list)\(opts\.get\("finish_parts"\) or finish\.PARTS\)'),
      (SRC + "route/finish.py", r'"return_vias" not in o\["parts"\] and setting_env\("finish_return_vias"')]),
    ("`python -m haslam.joint.cli run` (from the circuit and outline): feasibility check, `haslam.place`, the module "
     "stage (`optimize_modules`; `--no-modules` skips it), the bridge, repair windows until nothing improves "
     "(`--max-iters 0`: none), a finishing stage while the board is not clean (the whole bridge again, critical copper "
     "locked; `--no-finish`), then power copper, planes and return vias on the kept board "
     "(`haslam.route.finish.COPPER_PARTS`).",
     [(SRC + "joint/loop.py", r'if o\.get\("modules", True\)'),
      (SRC + "joint/loop.py", r"finish=True,\s+# a finishing stage"),
      (SRC + "joint/loop.py", r"final_power_copper=True"),
      (SRC + "joint/stages.py", r"parts = list\(parts or COPPER_PARTS\)"),
      (SRC + "joint/cli.py", r"from haslam\.feasibility import")]),
    ("The benchmark's staged control turns the module stage and the repair windows off, not the finishing stage: "
     "`--max-iters 0 --no-modules` (`SPRINT_BASES`), one attempt per seed, seeds 0 and 1, `HASLAM_BUDGET=work`.",
     [("tools/haslamres/haslamres.py", r'"--max-iters 0 --no-modules"'),
      ("tools/haslamres/haslamres.py", r"SPRINT_SEEDS = 2\b"),
      ("tools/haslamres/haslamres.py", r"HASLAM_BUDGET=work")]),
    ("Synthesized power stages (`haslam.stage`) are opt-in: nothing is held unless `stages.stage_modules` is set.",
     [(SRC + "joint/stages.py", r"all off unless stage_modules is set")]),
    ("Design pipeline stages: build, board, preflight, size, layout, physics, warnings, review, fab. No stage calls "
     "the advisor (`haslam.intent.advise`) or `haslam.sim`; `review` checks the header and age of `REVIEW.md`. Layout "
     "(`layout.sh`) runs four joint attempts (`restart.py`), breaks ties by routed physics and then widens power copper.",
     [("tools/research/llm-design/synth/scripts/layout.sh", r"--parallel 4 [\s\S]*--rank-score [\s\S]*haslam\.route\.power_copper"),
      ("tools/research/llm-design/synth/scripts/pipeline.py",
       r'STAGES = \["build", "board", "preflight", "size", "layout", "physics", "warnings", "review", "fab"\]'),
      ("tools/research/llm-design/synth/scripts/pipeline.py", r"REVIEW\.md"),
      ("tools/research/llm-design/synth/scripts/pipeline.py", r"\A(?![\s\S]*(advise|haslam\.sim))")]),
]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def assignment(rel, name):
    """(source text, value node) of the top-level `name = ...` in `rel`, found line by line: the file itself may need a
    newer Python than this one to parse."""
    lines = read(rel).splitlines()
    start = next((i for i, ln in enumerate(lines) if re.match(rf"{re.escape(name)}\s*(:[^=]+)?=", ln)), None)
    if start is None:
        raise SystemExit(f"{rel}: no top-level {name}")
    for end in range(start + 1, len(lines) + 1):
        text = "\n".join(lines[start:end]) + "\n"
        try:
            return text, ast.parse(text).body[0].value
        except SyntaxError:
            continue
    raise SystemExit(f"{rel}: {name} does not parse")


def constant(rel, name):
    return ast.literal_eval(assignment(rel, name)[1])


def options(rel, name):
    """[(key, default as source text, first clause of its comment)] of a `dict(...)` or `{...}` default table."""
    text, node = assignment(rel, name)
    if isinstance(node, ast.Call):
        pairs = [(k.arg, k.value) for k in node.keywords if k.arg]
    elif isinstance(node, ast.Dict):
        pairs = [(ast.literal_eval(k), v) for k, v in zip(node.keys, node.values)]
    else:
        return []       # a list of keys, no defaults
    notes = {t.start[0]: (t.string.lstrip("# ").strip(), t.line.strip().startswith("#"))
             for t in tokenize.generate_tokens(io.StringIO(text).readline) if t.type == tokenize.COMMENT}
    out = []
    for key, v in pairs:
        words, line = [], v.end_lineno
        if line in notes:
            words.append(notes[line][0])
            while line + 1 in notes and notes[line + 1][1]:
                line += 1
                words.append(notes[line][0])
        out.append((key, ast.unparse(v), clause(" ".join(words))))
    return out


def clause(text):
    """The first clause of a comment, at most COMMENT_CHARS characters, cut at a word."""
    text = re.sub(r"\s+", " ", text).replace("|", "/").replace("<", "\\<")
    text = re.split(r"(?<=[^.]{12})[.;] ", text, maxsplit=1)[0].rstrip(" .;,:")
    if len(text) > COMMENT_CHARS:
        text = text[:COMMENT_CHARS].rsplit(" ", 1)[0].rstrip(" ,;:(") + " …"
    if text.count("`") % 2:
        text = text.replace("`", "")
    return text


def is_switch(value):
    """A setting that turns something on or off or picks a mode: a truth value, 0, a small whole number, a word."""
    v = ast.literal_eval(value) if re.fullmatch(r"-?[\d.]+|True|False|'[^']*'|\"[^\"]*\"", value) else None
    if isinstance(v, (bool, str)):
        return True
    return isinstance(v, (int, float)) and (v == 0 or (isinstance(v, int) and 0 < v <= 2))


def last_change(rel, version):
    """The comment that says what `version` changed: from its `# N:` line to the end of that comment block."""
    m = re.search(rf"^# {version}: (.*(?:\n#  .*)*)", read(rel), re.M)
    return clause(re.sub(r"\n#\s+", " ", m.group(1))) if m else ""


def module_file(dotted):
    p = "haslam/src/" + dotted.replace(".", "/")
    return p + ".py" if (ROOT / (p + ".py")).exists() else p + "/__init__.py"


def env_switches():
    """{HASLAM_X: (default or None, first file that reads it)}."""
    out = {}
    pat = re.compile(r"""environ(?:\.get\(|\[)["'](HASLAM_[A-Z0-9_]+)["'](?:,\s*(["'][^"']*["']|[\d.]+)\s*\))?""")
    for base in ("haslam/src/haslam", "bench/src/haslambench"):
        for p in sorted((ROOT / base).rglob("*.py")):
            for name, default in pat.findall(p.read_text(encoding="utf-8")):
                old = out.get(name)
                if old is None or (old[0] is None and default):
                    out[name] = (default.strip("\"'") or None, p.relative_to(ROOT).as_posix())
    return out


def link(rel, text=None):
    return f"[{text or rel.removeprefix(SRC)}](../{rel})"


def render():
    for sentence, proofs in FLOW:
        for rel, rx in proofs:
            if not re.search(rx, read(rel)):
                raise SystemExit(f"tools/docs/state.py FLOW: {rel} no longer matches {rx!r}; check and rewrite:\n  {sentence}")
    prepare, score = "bench/src/haslambench/prepare.py", "bench/src/haslambench/score.py"
    spec, ver = constant(prepare, "TASK_SPEC"), constant(score, "SCORE_VERSION")
    fork = next(w for ln in read("bench/freerouting.ref").splitlines() for w in ln.split("#", 1)[0].split())
    kicad = re.search(r"KICAD_IMAGE_TAG:-([\w.\-]+)", read("bench/scripts/setup.sh")).group(1)
    finish = SRC + "route/finish.py"
    parts, copper, optional = (constant(finish, n) for n in ("PARTS", "COPPER_PARTS", "OPTIONAL"))
    s = ["# State at HEAD: versions, default flow, switches", "",
         "Scope: what the code in this tree does by default, generated by `python3 tools/docs/state.py` from the "
         "source; do not edit. Not here: how well it works -> [research map](research/README.md); what is not built -> "
         "[unbuilt](research/unbuilt-2612.md); every setting's full comment -> its module's `DEFAULTS`.",
         "Keys: state at HEAD, current state, default flow, what is on by default, main switches, switch list, "
         "score version, scorer version, task spec, current task spec, headline kind, freerouting pin, fork pin, "
         "current fork, KiCad version, KiCad pin, finish parts, module stage, plane choice, reference planes by default, "
         "sprint seeds, control recipe, environment variables, --set keys, haslam.settings", "",
         "## Versions", "", "| What | Value | Where |", "|---|---|---|",
         f"| Task spec | task spec {spec}: {last_change(prepare, spec)} | {link(prepare)} |",
         f"| Score version | score v{ver}: {last_change(score, ver)} | {link(score)} |",
         f"| Headline task kind | `{constant(prepare, 'HEADLINE_KIND')}` | {link(prepare)} |",
         f"| Freerouting fork (the freerouting pin) | `{fork}` | {link('bench/freerouting.ref')} |",
         f"| KiCad version (container) | {kicad} | {link('bench/scripts/setup.sh')} |",
         f"| Finish parts, bridge | {', '.join(parts)} | {link(finish)} |",
         f"| Finish parts, kept board of the joint flow | {', '.join(copper)} | {link(finish)} |",
         f"| Finish parts, only when named | {', '.join(optional)} | {link(finish)} |", "",
         "## Default flow", ""]
    s += [f"{i}. {sentence}" for i, (sentence, _) in enumerate(FLOW, 1)]
    s += ["", "## Switches", "",
          "Set one with `--set NAMESPACE.KEY=VALUE`. Listed: settings whose default is a truth value, a word, 0, 1 or 2; "
          "`False`, `0`, `0.0` and `''` mean off. Weights, limits and budgets are in the modules.", ""]
    registry = constant(SRC + "settings.py", "REGISTRY")
    for ns, (dotted, name) in registry.items():
        rel = module_file(dotted)
        rows = [(k, v, c) for k, v, c in options(rel, name) if is_switch(v)]
        if not rows:
            continue
        s += [f"### Switches: {ns or 'limits'}", "", f"{link(rel)}", "", "| Key | Default | Comment in the code |", "|---|---|---|"]
        s += [f"| `{k}` | `{v}` | {c} |" for k, v, c in rows]
        s += [""]
    s += ["## Environment variables", "", "Default shown where the code states one; a variable read in several files is listed at the first.", ""]
    s += ["| Read in | Variables |", "|---|---|"]
    by_file = {}
    for n, (d, rel) in sorted(env_switches().items()):
        by_file.setdefault(rel, []).append(f"`{n}`" + (f" = `{d}`" if d else ""))
    s += [f"| {link(rel)} | {', '.join(names)} |" for rel, names in sorted(by_file.items())]
    return "\n".join(s) + "\n"


def main():
    text = render()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print("stale: STATE.md - run tools/docs/state.py")
            sys.exit(1)
        return
    OUT.write_text(text, encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)}: {len(text.split())} words")


if __name__ == "__main__":
    main()
