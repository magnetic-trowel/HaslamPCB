#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build docs/SUBJECTS.md (term -> doc#section) and docs/IDS.md (idea id -> definition).

Terms come from each doc's `Keys:` line (see docs/CONVENTIONS.md), from the names of the code's modules
(haslam, haslambench) and from the settings docs/STATE.md lists. Each term links to the section of its doc whose
heading names it, else the one that mentions it most, else to the doc itself. A module's line ends with its source
file and the first clause of its docstring. Idea ids come from definition lines `- **XD113** ...`.
Order of a line's links: `rank`. A research page's link carries its status and month, so an old or failed line shows
as such in the grep. Run tools/docs/state.py first when code changed: this index reads docs/STATE.md.

    python3 tools/docs/subjects.py          # rewrite both files
    python3 tools/docs/subjects.py --check  # exit 1 if either file is stale
"""
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
OUT_SUBJECTS = DOCS / "SUBJECTS.md"
OUT_IDS = DOCS / "IDS.md"
PACKAGES = ("haslam/src/haslam", "bench/src/haslambench")
STATUSES = ("did not work", "not finished", "undecided", "untested idea", "superseded", "partial", "worked")
SETTING = re.compile(r"^\| `(\w+)` \| `")
MODULE_DOCS = 3        # docs a module's line links at most
ID_DEF = re.compile(r"^\s*[-*]\s+\*\*([A-Z]{1,4}\d{1,3}[a-z]?)\*\*\s*(.*)")


def slug(heading: str) -> str:
    """GitHub heading anchor: made from the rendered text, so a link counts with its text, not its URL."""
    heading = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    h = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return h.replace(" ", "-")


def split_keys(line: str) -> list[str]:
    """Split on commas/semicolons that are not inside brackets."""
    out, depth, cur = [], 0, ""
    for ch in line:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if ch in ",;" and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [k.strip().strip("`").strip() for k in out if k.strip()]


def sections(text: str):
    """Yield (anchor, heading, body) for each ## or ### section, outside code fences."""
    cur_h, cur_a, body, fence, seen = None, "", [], False, defaultdict(int)
    for line in text.splitlines():
        if line.startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"(#{2,3})\s+(.*)", line)
        if m:
            if cur_h is not None:
                yield cur_a, cur_h, "\n".join(body)
            cur_h = m.group(2)
            a = slug(cur_h)
            cur_a = a if not seen[a] else f"{a}-{seen[a]}"
            seen[a] += 1
            body = []
        else:
            body.append(line)
    if cur_h is not None:
        yield cur_a, cur_h, "\n".join(body)


def header(rel: str, text: str) -> tuple:
    """(status, "YYYY-MM" or None) a doc's title, name and header lines state. The status is the first word of
    docs/research/README.md's legend in a research page's `Status:` line; the month is the latest one stated."""
    head = text.splitlines()[:12]
    status = None
    for ln in head:
        m = re.match(r"\W*Status(?: at HEAD)?\b[^:]*:\W*(.*)", ln)
        if m and rel.startswith("research/"):
            found = [(m.group(1).lower().find(s), s) for s in STATUSES if s in m.group(1).lower()]
            status = min(found)[1] if found else None
            break
    dated = [ln for i, ln in enumerate(head) if i == 0 or re.match(r"\W*(Status|First published)\b", ln)]
    months = re.findall(r"\b(20\d\d-[01]\d)(?:-[0-3]\d)?\b", " ".join(dated))
    m = re.search(r"-(2\d)([01]\d)[a-z]?\.md$", rel)
    if m:
        months.append(f"20{m.group(1)}-{m.group(2)}")
    return status, max(months, default=None)


def month_number(month: str) -> int:
    return int(month[:4]) * 12 + int(month[5:7])


def rank(term: str, rel: str, text: str, newest: int = 0) -> float:
    """Higher = more likely the page to open: generated from the code (STATE.md), named in title or filename,
    mentioned often, recent (`newest`: month number of the newest dated doc; half a point lost per month, undated
    pages get none), not superseded, and a topic or research doc rather than an index or a list of ideas."""
    if rel == "STATE.md":
        return 100.0
    low = text.lower()
    title = low.split("\n", 1)[0]
    stem = Path(rel).stem.replace("-", " ")
    score = min(low.count(term), 20) / 4
    if term in title or term.replace(" ", "-") in rel or term in stem:
        score += 6
    if term == stem:
        score += 3
    if Path(rel).name == "README.md" or rel.startswith(("ideas/inventory", "digests/")) \
            or rel in ("INDEX.md", "CONVENTIONS.md"):
        score -= 4
    elif rel.startswith("ideas/"):
        score -= 2
    status, month = header(rel, text)
    if month and newest:
        score += max(0.0, 2.0 - 0.5 * (newest - month_number(month)))
    if status == "superseded":
        score -= 4
    return score


def best_section(term: str, secs: list) -> str:
    """Anchor of the section to open for `term`: the first whose heading names it, else the one that mentions it most
    (the first of equals; sources and open questions only when nothing else does), "" when none mentions it."""
    for a, h, _ in secs:
        if term in h.lower():
            return a
    count = [(b.lower().count(term) * (0.1 if h.lower() in ("sources", "open questions") else 1), -i, a)
             for i, (a, h, b) in enumerate(secs)]
    n, _, a = max(count, default=(0, 0, ""))
    return a if n else ""


def docstring(path: Path) -> str:
    """First clause of a module's docstring (read as text: the code may need a newer Python than this script)."""
    m = re.match(r'(?:\s*#.*\n|\s*\n)*[rR]?"""([\s\S]*?)"""', path.read_text(encoding="utf-8"))
    text = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
    text = re.split(r"(?<=\w{3})[.;] ", text, maxsplit=1)[0].rstrip(".")
    if len(text) > 110:
        text = text[:110].rsplit(" ", 1)[0] + " ..."
    return text.replace("[", "(").replace("]", ")")


def modules():
    """(name, path from the repo root, spellings a doc uses for it) of every module of the packages."""
    for base in PACKAGES:
        for p in sorted((ROOT / base).rglob("*.py")):
            if p.stem in ("__init__", "__main__"):
                continue
            inner = p.relative_to(ROOT / base).with_suffix("").as_posix()
            pkg = Path(base).name
            names = [f"{pkg}.{inner.replace('/', '.')}", f"{inner}.py" if "/" in inner else f"{pkg}/{inner}.py"]
            if "_" in p.stem:
                names.append(p.stem)
            yield p.stem, p.relative_to(ROOT).as_posix(), names


def collect():
    terms = defaultdict(list)  # lower term -> [(display, link, rank)]
    code = defaultdict(list)   # lower module name -> [(path from docs/, docstring clause)]
    ids = {}
    docs = {}
    for p in sorted(DOCS.rglob("*.md")):
        if p not in (OUT_SUBJECTS, OUT_IDS):
            docs[p.relative_to(DOCS).as_posix()] = p.read_text(errors="ignore")
    secs = {rel: list(sections(text)) for rel, text in docs.items()}
    months = [header(rel, text)[1] for rel, text in docs.items()]
    newest = max((month_number(m) for m in months if m), default=0)

    def add(key, display, rel, mention=None):
        a = best_section((mention or key).lower(), secs[rel])
        terms[key].append((display, f"{rel}#{a}" if a else rel, rank((mention or key).lower(), rel, docs[rel], newest)))

    for rel, text in docs.items():
        for line in text.splitlines()[:15]:
            if line.startswith("Keys:"):
                for k in split_keys(line[5:]):
                    add(k.lower(), k, rel)
                break
        cur_anchor = ""
        for line in text.splitlines():
            m = re.match(r"#{2,3}\s+(.*)", line)
            if m:
                cur_anchor = slug(m.group(1))
            m = SETTING.match(line) if rel == "STATE.md" else None
            if m:
                terms[m.group(1).lower()].append((m.group(1), f"{rel}#{cur_anchor}", 100.0))
            m = ID_DEF.match(line)
            if m and m.group(1) not in ids:
                name = re.split(r"[:(;]", m.group(2), 1)[0].strip()[:70]
                ids[m.group(1)] = (name, f"{rel}#{cur_anchor}" if cur_anchor else rel)

    low = {rel: text.lower() for rel, text in docs.items()}
    for stem, path, names in modules():
        code[stem.lower()].append((f"../{path}", docstring(ROOT / path)))
        have = {link.partition("#")[0] for _, link, _ in terms[stem.lower()]}
        found = []
        for rel, text in low.items():
            said = max(names, key=lambda n: text.count(n.lower()))
            if rel not in have and said.lower() in text:
                found.append((rank(said.lower(), rel, docs[rel], newest), rel, said))
        for _, rel, said in sorted(found, key=lambda f: (-f[0], f[1]))[:MODULE_DOCS]:
            add(stem.lower(), stem, rel, said)
    tags = {rel: tag(*header(rel, text)) for rel, text in docs.items() if rel.startswith("research/")}
    return terms, code, tags, ids


def tag(status, month):
    said = ", ".join(x for x in (status, month) if x)
    return f" ({said})" if said else ""


def short(link: str) -> str:
    """`topics/physics/lens-cd.md#a-the-passport` -> `physics/lens-cd#a-the-passport`."""
    path, _, frag = link.partition("#")
    path = path.removeprefix("topics/").removesuffix(".md")
    return f"{path}#{frag}" if frag else path


def render(terms, code, tags, ids):
    s = ["# Subject index", "",
         "Generated by `tools/docs/subjects.py` from each doc's `Keys:` line, the module names and the settings in "
         "[STATE.md](STATE.md); do not edit.",
         "Use: `grep -i '<term>' docs/SUBJECTS.md`. The first link is the likeliest main doc; "
         "`code` links a module's source. What the code does now: [STATE.md](STATE.md). Idea ids (XD113, OP38, ...): [IDS.md](IDS.md).", ""]
    letter = None
    for kl in sorted(terms, key=lambda t: re.sub(r"^\W+", "", t)):
        first = (re.sub(r"^\W+", "", kl)[:1] or "#").upper()
        first = first if first.isalpha() else "#"
        if first != letter:
            letter = first
            s += ["", f"## {letter}", ""]
        entries = sorted(terms[kl], key=lambda e: -e[2])
        links = []
        for _, link, _ in entries:
            if link not in links:
                links.append(link)
        said = [f"[{short(l)}]({l}){tags.get(l.partition('#')[0], '')}" for l in links]
        said += [f"[code {path.split('/', 4)[-1]}]({path})" + (f" {doc}" if doc else "") for path, doc in code.get(kl, ())]
        s.append(f"- {entries[0][0] if entries else kl}: " + "; ".join(said))
    t = ["# Idea ids", "",
         "Generated by `tools/docs/subjects.py` from definition lines `- **ID** ...`; do not edit.",
         "Use: `grep -w XD113 docs/IDS.md`.", "",
         "| Id | Name | Defined in |", "|---|---|---|"]
    def key(i):
        m = re.match(r"([A-Z]+)(\d+)([a-z]?)", i)
        return (m.group(1), int(m.group(2)), m.group(3))
    for i in sorted(ids, key=key):
        name, link = ids[i]
        t.append(f"| {i} | {name.replace('|', '/')} | [{short(link)}]({link}) |")
    return "\n".join(s) + "\n", "\n".join(t) + "\n"


def main():
    subjects, idtab = render(*collect())
    if "--check" in sys.argv:
        stale = [p.name for p, new in ((OUT_SUBJECTS, subjects), (OUT_IDS, idtab))
                 if not p.exists() or p.read_text() != new]
        if stale:
            print("stale:", ", ".join(stale), "- run tools/docs/subjects.py")
            sys.exit(1)
        return
    OUT_SUBJECTS.write_text(subjects)
    OUT_IDS.write_text(idtab)
    print(f"{OUT_SUBJECTS.relative_to(ROOT)}: {subjects.count(chr(10))} lines; "
          f"{OUT_IDS.relative_to(ROOT)}: {len(idtab.splitlines()) - 7} ids")


if __name__ == "__main__":
    main()
