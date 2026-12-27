# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Relative links in the docs point at files and headings that exist."""
import re
import sys
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/docs"))
from subjects import slug  # noqa: E402

LINK = re.compile(r"\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)")
FENCE = re.compile(r"^(```|~~~).*?^\1", re.S | re.M)


def test_slug_uses_the_rendered_text_of_a_heading():
    assert slug("PDN ([rules](../a/b.md), `x_y`)") == "pdn-rules-x_y"


@lru_cache(None)
def anchors(path):
    text, out, seen = FENCE.sub("", path.read_text()), set(), {}
    for m in re.finditer(r"^#{1,6}\s+(.*?)\s*#*$", text, re.M):
        s = slug(m[1])
        n = seen.get(s, 0)
        seen[s] = n + 1
        out.add(f"{s}-{n}" if n else s)
    return out | set(re.findall(r"<a (?:id|name)=\"([^\"]+)\"", text))


def broken():
    pages = [*(ROOT / "docs").rglob("*.md"), *(ROOT / "bench").glob("*.md"), *(ROOT / "bench/suites").rglob("*.md"),
             *(ROOT / "bench/results").glob("*.md"), *(ROOT / "reports").glob("*.md"), *ROOT.glob("*.md"), ROOT / "haslam/README.md"]
    for page in pages:
        for target in LINK.findall(re.sub(r"`[^`\n]*`", "", FENCE.sub("", page.read_text()))):
            if re.match(r"[a-z][a-z0-9+.-]*:", target):
                continue
            name, _, frag = unquote(target).partition("#")
            dest = (page.parent / name).resolve() if name else page
            if not dest.exists():
                yield f"{page.relative_to(ROOT)}: {target}: no such file"
            elif frag and dest.suffix == ".md" and frag not in anchors(dest):
                yield f"{page.relative_to(ROOT)}: {target}: no such heading"


def test_relative_links_resolve():
    bad = sorted(set(broken()))
    assert not bad, f"{len(bad)} broken links:\n" + "\n".join(bad)
