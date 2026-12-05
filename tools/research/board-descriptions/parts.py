# SPDX-License-Identifier: GPL-3.0-or-later
"""Parts summary of a corpus board, read from its own .kicad_pcb (no network).

Gives what a designer's brief names besides purpose: the ICs, modules, connectors,
crystals, switches and power parts, with values, plus counts of passives. Run it where the
local corpus is (`~/haslam-boards`), then join with build.py's records by id.

Usage:
  python parts.py BOARD.kicad_pcb                  # print one summary
  python parts.py --corpus ~/haslam-boards OUT.jsonl  # every board in the corpus
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# reference prefix -> class
CLASS = [
    (r"^(U|IC|Q?U)\d", "ic"), (r"^(MOD|M|A)\d", "module"), (r"^(J|P|CN|CON|X|USB|H?DR)\d", "connector"),
    (r"^(Y|XT|XTAL|OSC|X)\d", "crystal"), (r"^(SW|S|BTN|B)\d", "switch"), (r"^(Q|T|M)\d", "transistor"),
    (r"^(LED|D)\d", "diode"), (r"^(L)\d", "inductor"), (r"^(FB|FL|E)\d", "ferrite"), (r"^(F|PTC)\d", "fuse"),
    (r"^(R|RN|RV|VR|POT)\d", "resistor"), (r"^(C|CP)\d", "capacitor"), (r"^(K|RL|RLY)\d", "relay"),
    (r"^(BT|BAT)\d", "battery"), (r"^(TP)\d", "testpoint"), (r"^(H|MH|MK|FID|FD|REF|G|LOGO)\d*", "mechanical"),
    (r"^(JP|SJ)\d", "jumper"), (r"^(ANT|AE)\d", "antenna"), (r"^(LS|BZ|SP)\d", "audio"),
]
NOTABLE = ("ic", "module", "connector", "crystal", "relay", "antenna", "audio", "battery", "transistor", "inductor", "switch",
           "other")


def classify(ref: str, fp: str, value: str) -> str:
    fpl = fp.lower()
    if "crystal" in fpl or "oscillator" in fpl:
        return "crystal"
    if re.search(r"led", fpl) and ref[:1] == "D":
        return "led"
    if "mountinghole" in fpl or "fiducial" in fpl or "testpoint" in fpl and ref.startswith("TP"):
        return "mechanical" if "testpoint" not in fpl else "testpoint"
    for rx, c in CLASS:
        if re.match(rx, ref, re.I):
            if c == "connector" and ref[:1].upper() == "X" and "crystal" in fpl:
                return "crystal"
            return c
    return "other"


STACKUP_WORDS = re.compile(r"^(top|bottom|inner|layer|f\.|b\.|in\d)\b.*(silk|mask|paste|copper|name|dielectric|type)|"
                           r"^(not specified|layer name|thickness.*|material|color|epsilon.*|loss tangent|"
                           r"copper finish.*|board thickness.*|impedance control.*|castellated pads.*|plated board edge.*|"
                           r"edge card connectors.*|dielectric.*|core|prepreg)$", re.I)
FP_RE = re.compile(r'^\s*\((footprint|module)\s+"?([^"\s)]+)"?', re.M)


def footprints(text: str):
    """Yield (ref, value, lib:footprint) for every footprint/module in a board file."""
    starts = [m for m in FP_RE.finditer(text)]
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        block = text[m.start(): min(end, m.start() + 200_000)]
        fp = m.group(2)
        ref = re.search(r'\(property\s+"Reference"\s+"([^"]*)"', block) or re.search(r'\(fp_text\s+reference\s+"?([^"\s)]*)"?', block)
        val = re.search(r'\(property\s+"Value"\s+"([^"]*)"', block) or re.search(r'\(fp_text\s+value\s+"((?:[^"\\]|\\.)*)"', block) \
            or re.search(r'\(fp_text\s+value\s+([^\s)]+)', block)
        yield (ref.group(1) if ref else "?"), (val.group(1) if val else ""), fp


def summarize(path: Path) -> dict:
    text = path.read_text(errors="replace")
    counts: Counter = Counter()
    notable: dict[str, Counter] = defaultdict(Counter)
    for ref, val, fp in footprints(text):
        if ref.startswith("#") or ref in ("", "?", "REF**"):
            counts["unreferenced"] += 1
            continue
        if re.search(r"logo|fiducial|mountinghole|testpoint|tooling|symbol|graphic|label|silk|kibuzzard|^MP_Pad", fp.split(":")[-1], re.I) \
                or val.startswith(("Val*", "G***")):
            counts["mechanical"] += 1
            continue
        c = classify(ref, fp, val)
        counts[c] += 1
        if c in NOTABLE:
            name = val if val and val not in ("~", "DNP") else fp.split(":")[-1]
            short_fp = fp.split(":")[-1]
            key = name if c in ("ic", "module", "crystal", "relay", "antenna") else f"{name} [{short_fp}]"
            notable[c][key] += 1
    return {"counts": dict(counts), "notable": {k: dict(v.most_common(25)) for k, v in notable.items()},
            "nets": named_nets(text), **board_words(text)}


def named_nets(text: str, limit: int = 200) -> list[str]:
    """Designer-named nets (interfaces, rails, buses); KiCad's automatic Net-(...)/unconnected-(...) names dropped."""
    names = set(re.findall(r'^\s*\(net \d+ "((?:[^"\\]|\\.)*)"\)', text, re.M))
    names |= set(re.findall(r'^\s*\(net \d+ ([^\s"()]+)\)', text, re.M))
    keep = sorted(n for n in names if n and not re.match(r"^(Net-|unconnected-|N\$|N-\d|/?N\d+$)", n, re.I))
    # hierarchical sheet paths: keep the leaf name, de-duplicated
    leaf = []
    for n in keep:
        short = n.rsplit("/", 1)[-1] if "/" in n else n
        if short and short not in leaf:
            leaf.append(short)
    return leaf[:limit]


def board_words(text: str) -> dict:
    """Title block and free text the designer put on the board (silk, fab, user layers)."""
    tb = {}
    m = re.search(r"\(title_block(.*?)\n  \)", text, re.S)
    if m:
        for k, q, u in re.findall(r'\((title|rev|company|comment \d+)\s+(?:"((?:[^"\\]|\\.)*)"|([^\s")][^)]*))\)', m.group(1)):
            v = q or u
            if v.strip():
                tb[k] = v.strip()
    words = []
    for blk in re.finditer(r'^\s*\(gr_text\s+"((?:[^"\\]|\\.)*)"(.{0,400})', text, re.M | re.S):
        t = blk.group(1).replace("\\n", " ").strip()
        if len(re.findall(r"[A-Za-z]{3,}", t)) >= 2 and not re.match(r"^\$\{", t):
            words.append(t)
    for blk in re.finditer(r'^\s*\(gr_text\s+([^\s"()]+)', text, re.M):  # KiCad 5 unquoted text
        t = blk.group(1)
        if len(re.findall(r"[A-Za-z]{3,}", t)) >= 1 and len(t) > 4:
            words.append(t)
    seen, uniq = set(), []
    for w in words:
        if STACKUP_WORDS.match(w):
            continue
        if w.lower() not in seen:
            seen.add(w.lower())
            uniq.append(w[:200])
    return {"title_block": tb, "board_text": uniq[:20]}


def sentence(s: dict) -> str:
    """One plain-English line listing the parts, for a brief."""
    n = s["notable"]
    bits = []

    def lst(cat, label, k=12):
        if cat in n:
            items = [f"{v}× {name}" if v > 1 else name for name, v in list(n[cat].items())[:k]]
            bits.append(f"{label}: " + ", ".join(items))
    lst("ic", "ICs")
    lst("module", "modules")
    lst("crystal", "timing")
    lst("connector", "connectors", 10)
    lst("relay", "relays")
    lst("antenna", "antennas")
    lst("switch", "switches", 6)
    lst("other", "other parts", 10)
    c = s["counts"]
    passives = ", ".join(f"{c[k]} {k}s" for k in ("resistor", "capacitor", "inductor", "diode", "led", "transistor") if c.get(k))
    if passives:
        bits.append("also " + passives)
    return "; ".join(bits)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--corpus", action="store_true", help="target is a corpus folder (boards/<id>/board.kicad_pcb)")
    a = ap.parse_args()
    if not a.corpus:
        s = summarize(Path(a.target))
        print(json.dumps(s, indent=1))
        print(sentence(s))
        return
    with open(a.out, "w") as fo:
        for b in sorted(Path(a.target, "boards").iterdir()):
            p = b / "board.kicad_pcb"
            if not p.exists():
                continue
            try:
                s = summarize(p)
            except Exception as e:  # noqa: BLE001
                print(f"{b.name}: {e!r}", file=sys.stderr)
                continue
            fo.write(json.dumps({"id": b.name, **s, "parts_sentence": sentence(s)}) + "\n")


if __name__ == "__main__":
    main()
