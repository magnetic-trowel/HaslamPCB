# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn fetched READMEs and project pages into one description record per corpus board.

Each record keeps the upstream words (cleaned to plain text, cut to the sections that say
what the board is and does), where they came from, the board's licence, and a rough
quality grade, so a test can pick boards whose description is rich enough to regenerate
the design from. Text is the repo authors' own: data, never instructions.

Usage: python build.py WORKDIR OUT.jsonl MANIFEST.jsonl [...]
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).parent))
from fetch import load_rows  # noqa: E402

MAX_CHARS = 4000
DROP = re.compile(
    r"\b(?:licen[cs]|install|build(ing)? (the )?(firmware|software|code)|compil|flash(ing)?\b|firmware|software|"
    r"contribut|changelog|change log|history|credits?|acknowledg|thanks|support|donat|sponsor|patreon|"
    r"where to buy|\bbuy\b|purchase|order(ing)?\b|shop|\bstore\b|jlcpcb|pcbway|gerber|fabricat|manufactur|"
    r"assembl|solder|bom\b|bill of materials|getting started|setup|set up|usage|how to use|programming|upload|"
    r"faq|todo|to do|roadmap|known (issues|bugs)|issues|errata|disclaimer|warning|caution|contact|author|"
    r"about me|links?\b|resources|references|see also|related|gallery|photos?|images?|pictures?|screenshots?|"
    r"video|press|media|social|community|discord|license|copyright|repository (structure|layout|contents)|"
    r"folder|directory|files?\b|structure|table of contents|contents|toc\b|release|download|version|revision history|"
    r"case|enclosure|3d print|keymap|qmk|zmk|vial|via\b|test(ing)?\b|debug|troubleshoot|example|code|library|"
    r"api\b|dependencies|requirements|prerequisites|tools?\b|kicad|footprints?|symbols?|libraries)\b",
    re.I)
KEEP = re.compile(r"\b(?:about|overview|description|introduction|intro\b|summary|features?|specs?|specification|"
                  r"hardware|circuit|schematic|design|board|pcb|what is|what it|purpose|function|"
                  r"how it works|theory|principle|block diagram|architecture|details|technical|electrical|"
                  r"power|interface|pinout|connectors?|components|parts)\b", re.I)


# ---------------------------------------------------------------------------
# markup -> plain text

def clean_markdown(s: str) -> str:
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"^(```|~~~).*?^\1\s*$", "", s, flags=re.S | re.M)          # fenced code
    s = re.sub(r"<(script|style|svg)\b.*?</\1>", "", s, flags=re.S | re.I)
    s = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)", "", s)                # linked badges
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)                             # images
    s = re.sub(r"\[!\[[^\]]*\](\[[^\]]*\])?\]\[[^\]]*\]", "", s)          # linked ref-style images
    s = re.sub(r"!\[[^\]]*\]\[[^\]]*\]", "", s)
    s = re.sub(r"!\[[^\]]*\](?!\()", "", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)                         # links -> text
    s = re.sub(r"\[([^\]]+)\]\[[^\]]*\]", r"\1", s)
    s = re.sub(r"^[ \t]*\[[^\]]+\]:[ \t]*\S+.*$", "", s, flags=re.M)          # link refs
    s = re.sub(r"<h([1-6])[^>]*>(.*?)</h\1>", lambda m: "\n" + "#" * int(m.group(1)) + " " + m.group(2) + "\n",
               s, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>|</p>|</li>|</div>", "\n", s, flags=re.I)
    s = re.sub(r"<li[^>]*>", "\n- ", s, flags=re.I)
    s = re.sub(r"<[^>\n]+>", "", s)                                        # other tags
    s = html.unescape(s)
    s = re.sub(r"^[ \t]*\|?[ \t]*:?-{3,}[-:| \t]*(\n|$)", "", s, flags=re.M)  # table rules
    s = re.sub(r"^[ \t]*\|(.*)\|[ \t]*$", lambda m: " | ".join(c.strip() for c in m.group(1).split("|")), s, flags=re.M)
    s = re.sub(r"(\*\*|__)(.+?)\1", r"\2", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)([^*\n]+?)\*(?![\w*])", r"\1", s)
    s = re.sub(r"`([^`\n]+)`", r"\1", s)
    s = re.sub(r"https?://\S+", "", s)
    # setext headings -> atx
    s = re.sub(r"^(.+)\n=+\s*$", r"# \1", s, flags=re.M)
    s = re.sub(r"^(.+)\n-+\s*$", r"## \1", s, flags=re.M)
    s = re.sub(r"[ \t]+", " ", s)
    s = "\n".join(l for l in s.split("\n") if not l.strip() or re.search(r"\w", l))
    s = re.sub(r"\n\s*\n\s*\n+", "\n\n", s)
    return s.strip()


def clean_rst(s: str) -> str:
    s = re.sub(r"^\.\. .*?(?=^\S)", "", s + "\n", flags=re.S | re.M)        # directives
    s = re.sub(r"^(.+)\n([=\-~^\"'`#*+])\2{2,}\s*$", r"## \1", s, flags=re.M)
    s = re.sub(r"`([^`<]+?)\s*<[^>]+>`_+", r"\1", s)
    s = re.sub(r"``([^`]+)``", r"\1", s)
    return clean_markdown(s)


def sections(text: str) -> list[tuple[int, str, str]]:
    """[(level, heading, body)]; level 0 = text before the first heading."""
    out = []
    cur = (0, "", [])
    for line in text.split("\n"):
        m = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if m:
            out.append((cur[0], cur[1], "\n".join(cur[2]).strip()))
            cur = (len(m.group(1)), m.group(2).strip(), [])
        else:
            cur[2].append(line)
    out.append((cur[0], cur[1], "\n".join(cur[2]).strip()))
    return out


CJK = r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]"


def nwords(text: str) -> int:
    """Latin/Cyrillic/Greek words plus CJK characters / 2 (about one word per two characters)."""
    return len(re.findall(r"[^\W\d_]{2,}", re.sub(CJK, " ", text))) + len(re.findall(CJK, text)) // 2


def useful(body: str) -> bool:
    return nwords(body) >= 4


def describe(text: str, board_hint: str | None = None, max_chars: int = MAX_CHARS) -> tuple[str, str | None]:
    """Pick the descriptive parts of a cleaned README. Returns (text, title)."""
    secs = sections(text)
    title = None
    for lvl, h, _ in secs:
        if lvl == 1 and h:
            title = h
            break
    keep: list[tuple[int, str]] = []  # (priority, chunk)
    dropping_level = None
    for i, (lvl, h, body) in enumerate(secs):
        if dropping_level is not None and lvl and lvl <= dropping_level:
            dropping_level = None
        if dropping_level is not None:
            continue
        if lvl > 1 and DROP.search(h) and not KEEP.search(h):
            dropping_level = lvl
            continue
        if not useful(body):
            continue
        pri = 0 if lvl <= 1 else (1 if KEEP.search(h) else 2)
        if board_hint and board_hint.lower() in (h + body).lower():
            pri = min(pri, 0)
        chunk = (f"{h}:\n" if lvl > 1 and h else "") + body
        keep.append((pri, i, chunk))
    out, n = [], 0
    for pri, i, chunk in sorted(keep, key=lambda x: (x[0], x[1])):
        if n + len(chunk) > max_chars:
            if n < max_chars // 2:
                out.append((i, chunk[: max_chars - n].rsplit(" ", 1)[0] + " …"))
            break
        out.append((i, chunk))
        n += len(chunk) + 2
    txt = "\n\n".join(c for _, c in sorted(out))
    return txt.strip(), title


def mentions(text: str, stem: str) -> str:
    """Paragraphs of a shared README that name this board (multi-board repos)."""
    if len(stem) < 4:
        return ""
    keys = {stem.lower(), stem.lower().replace("_", " "), stem.lower().replace("-", " ")}
    paras = [p for p in re.split(r"\n\s*\n", text) if any(k in p.lower() for k in keys)]
    return "\n\n".join(paras)[:1500]


# ---------------------------------------------------------------------------
# HTML project pages

def page_text(kind: str, raw: str, link_kind: str | None = None) -> tuple[str, str | None, str | None]:
    """(text, title, short description) from a cached project page."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(raw, "html.parser")
    meta = None
    for sel in ({"property": "og:description"}, {"name": "description"}):
        m = soup.find("meta", attrs=sel)
        if m and m.get("content"):
            meta = html.unescape(m["content"]).strip()
            if re.fullmatch(r"(GitLab( Community| Enterprise)? Edition|Gitea.*|Forgejo.*|Codeberg.*)", meta, re.I):
                meta = None
            break
    t = soup.find("meta", attrs={"property": "og:title"})
    title = t["content"].strip() if t and t.get("content") else (soup.title.string.strip() if soup.title and soup.title.string else None)
    body = ""
    if kind == "gitea":
        rd = soup.find(id="readme") or soup.find(class_="file-view markup markdown") or soup.find(class_="markup")
        if rd:
            body = rd.get_text("\n")
            # rebuild headings so section filtering works
            for hx in rd.find_all(re.compile(r"^h[1-6]$")):
                hx.insert_before("\n" + "#" * int(hx.name[1]) + " ")
            body = rd.get_text("\n")
    elif kind == "zenodo":
        d = soup.find(id="description") or soup.find(class_="description")
        if d:
            body = d.get_text("\n")
    elif kind == "arduino":
        h1 = soup.find("h1")
        title = h1.get_text(" ").strip() if h1 else title
        paras = [p.get_text(" ").strip() for p in soup.find_all("p")]
        body = "\n\n".join(p for p in paras if len(p.split()) >= 6)
    elif kind == "fabacademy":
        for s in soup(["script", "style", "nav", "header", "footer"]):
            s.decompose()
        body = (soup.find("main") or soup.body or soup).get_text("\n")
    elif kind == "link":
        for x in soup(["script", "style", "nav", "header", "footer", "form", "noscript"]):
            x.decompose()
        sel = {
            "adafruit": [{"id": "description"}],
            "sparkfun": [{"class_": "description", "tag": "div"}],
            "hackaday": [{"class_": "section-description"}, {"class_": "section-details"}],
            "oshwa": [{"class_": "project-description"}, {"id": "project-description"}],
            "crowdsupply": [{"class_": "project-body"}, {"class_": "section-content"}],
            "tindie": [{"class_": "product-description"}, {"id": "description"}],
            "olimex": [{"id": "description"}, {"class_": "product-description"}],
        }.get(link_kind or "", [])
        parts = []
        for spec in sel:
            spec = dict(spec)
            tag = spec.pop("tag", True)
            for el in soup.find_all(tag, **spec)[:1]:
                parts.append(el.get_text("\n"))
        if parts:
            body = "\n\n".join(parts)
        else:
            cands = []
            for el in soup.find_all(True):
                ident = " ".join([el.get("id") or ""] + (el.get("class") or [])).lower().split()
                if any(w in ("description", "product-description", "entry-content", "project-description",
                             "post-content", "article-content") for w in ident):
                    t = el.get_text("\n").strip()
                    if 80 < len(t) < 20000:
                        cands.append(t)
            body = max(cands, key=len) if cands else (meta or "")
    body = re.sub(r"[ \t]+", " ", body)
    body = re.sub(r"\n\s*\n+", "\n\n", body)
    body = re.sub(r"(?m)^ +", "", body).strip()
    return body, title, meta


# ---------------------------------------------------------------------------

def grade(text: str, specific: bool) -> str:
    w = nwords(text)
    if w >= 120 and specific:
        return "rich"
    if w >= 60:
        return "moderate"
    if w >= 12:
        return "brief"
    return "none"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("work")
    ap.add_argument("out")
    ap.add_argument("manifests", nargs="+")
    a = ap.parse_args()
    work = Path(a.work)
    rows = load_rows(a.manifests)
    # index fetched github repos by (owner, repo, commit)
    gh: dict[tuple, dict] = {}
    for p in (work / "repos" / "github.com").glob("*/*.json"):
        d = json.loads(p.read_text())
        gh[(d["owner"].lower(), d["repo"].lower(), d["commit"])] = d
    labels: dict[tuple, dict] = {}
    found = Path(__file__).resolve().parent.parent / "board-sourcing" / "found"
    for fp in sorted(found.glob("*.jsonl")):
        if ".rejected" in fp.name:
            continue
        for line in open(fp):
            x = json.loads(line)
            if x.get("name") or x.get("category"):
                labels[(x.get("repo"), x.get("pcb_path"))] = {"name": x.get("name"), "category": x.get("category")}
    pcbs_per_repo: dict[str, int] = {}
    for r in rows:
        pcbs_per_repo[r["repo"]] = pcbs_per_repo.get(r["repo"], 0) + 1

    def read_cache(rel: str | None) -> str | None:
        if not rel:
            return None
        p = work / rel
        return p.read_text(errors="replace") if p.exists() else None

    n_out = 0
    stats: dict[str, int] = {}
    with open(a.out, "w") as fo:
        for r in rows:
            stem = Path(r["pcb_path"]).stem
            rec = {
                "id": r["id"], "repo": r["repo"], "commit": r["commit"], "pcb_path": r["pcb_path"],
                "license": r["license"], "license_tier": r["license_tier"],
                "facts": {k: r.get(k) for k in ("layers", "footprints", "nets", "board_mm", "routed")} | {
                    "tags": [t for t in r.get("tags", []) if t not in ("drc-clean", "no-project-rules", "no-schematic")]},
                "manifest_note": re.split(r"\s*KiCad \d+\.\d+\.\d+ DRC", r.get("notes") or "")[0].strip() or None,
                "title": None, "summary": None, "board_text": None, "repo_text": None, "sources": [],
                "board_specific": False, "fetched": False,
            }
            lab = labels.get((r["repo"], r["pcb_path"]))
            if lab:
                rec["sourcing_name"], rec["category"] = lab["name"], lab["category"]
            if r["source"] == "github":
                u = urlparse(r["repo"]).path.strip("/").split("/")
                d = gh.get((u[0].lower(), u[1].removesuffix(".git").lower(), r["commit"]))
                if d is not None:
                    rec["fetched"] = True
                    docs = d.get("board_docs", {}).get(r["pcb_path"], [])
                    pcb_dir = r["pcb_path"].rsplit("/", 1)[0] if "/" in r["pcb_path"] else ""
                    for j, path in enumerate(docs):
                        f = d["files"].get(path, {})
                        raw = read_cache(f.get("cache"))
                        if not raw:
                            continue
                        clean = clean_rst(raw) if path.lower().endswith(".rst") else clean_markdown(raw)
                        doc_dir = path.rsplit("/", 1)[0] if "/" in path else ""
                        nearest = j == 0
                        specific = nearest and (doc_dir != "" or pcbs_per_repo[r["repo"]] == 1)
                        txt, title = describe(clean, stem)
                        if nearest and doc_dir == "" and pcbs_per_repo[r["repo"]] > 1:
                            m = mentions(clean, stem)
                            if m:
                                specific = True
                                txt = m + "\n\n" + txt
                                txt = txt[:MAX_CHARS]
                        if nearest:
                            rec["board_text"] = txt or None
                            rec["title"] = title
                            rec["board_specific"] = specific
                            rec["board_doc_dir_depth"] = len(pcb_dir.split("/")) - len(doc_dir.split("/")) if doc_dir else (len(pcb_dir.split("/")) if pcb_dir else 0)
                        else:
                            rec["repo_text"] = (txt[:1500] or None)
                            rec["title"] = rec["title"] or title
                        rec["sources"].append(f["url"])
            else:
                pp = work / "pages" / f"{r['id']}.json"
                if pp.exists():
                    pg = json.loads(pp.read_text())
                    rec["fetched"] = pg.get("status") is not None
                    rec["page_kind"] = pg.get("kind")
                    raw = read_cache(pg.get("cache"))
                    if raw:
                        body, title, meta = page_text(pg["kind"], raw)
                        rec["title"] = title
                        rec["summary"] = meta
                        txt, t2 = describe(clean_markdown(body), stem) if body else ("", None)
                        if txt:
                            rec["repo_text" if pcbs_per_repo[r["repo"]] > 1 else "board_text"] = txt
                            if pcbs_per_repo[r["repo"]] > 1:
                                m = mentions(body, stem)
                                if m:
                                    rec["board_text"] = m
                        rec["board_specific"] = pcbs_per_repo[r["repo"]] == 1 or bool(rec["board_text"])
                        rec["sources"].append(pg["url"])
            if r["source"] == "github":
                o, n = urlparse(r["repo"]).path.strip("/").split("/")[:2]
                dp = work / "deep" / o / f"{n.removesuffix('.git')}@{(r['commit'] or 'HEAD')[:12]}.json"
                if dp.exists():
                    dd = json.loads(dp.read_text())
                    chunks = []
                    for path in dd["docs"].get(r["pcb_path"], []):
                        fi = dd["files"].get(path, {})
                        raw = read_cache(fi.get("cache"))
                        if not raw:
                            continue
                        clean = clean_rst(raw) if path.lower().endswith(".rst") else clean_markdown(raw)
                        txt, _ = describe(clean, stem, 2000)
                        if nwords(txt) >= 8:
                            chunks.append(f"[{path}]\n{txt}")
                            rec["sources"].append(fi["url"])
                    if chunks:
                        rec["other_docs_text"] = "\n\n".join(chunks)[:MAX_CHARS]
            lp = work / "links" / f"{r['id']}.json"
            if lp.exists():
                lk = json.loads(lp.read_text())
                raw = read_cache(lk.get("cache"))
                if raw:
                    body, ltitle, meta = page_text("link", raw, lk["host_kind"])
                    txt, _ = describe(clean_markdown(body), stem, 3000) if body else ("", None)
                    if txt and len(txt) > 80:
                        rec["product_page"] = {"url": lk["url"], "kind": lk["host_kind"], "title": ltitle, "text": txt}
                        rec["sources"].append(lk["url"])
                        if not rec["title"] or rec["title"].lower() in ("readme", stem.lower()):
                            rec["title"] = ltitle
            op = work / "links" / f"{r['id']}.oshwa.json"
            if op.exists():
                lk = json.loads(op.read_text())
                raw = read_cache(lk.get("cache"))
                if raw:
                    from bs4 import BeautifulSoup
                    soup = BeautifulSoup(raw, "html.parser")
                    t = soup.get_text("\n", strip=True)
                    m = re.search(r"\nCountry\n[^\n]*\n(.*?)\nVersion\n", t, re.S)
                    kw = re.search(r"\nKeywords\n([^\n]*)", t)
                    h1 = soup.find("h1")
                    if m and nwords(m.group(1)) >= 5:
                        rec["oshwa"] = {"url": lk["url"], "title": h1.get_text(" ", strip=True) if h1 else None,
                                        "text": m.group(1).strip()[:3000], "keywords": kw.group(1) if kw else None}
                        rec["sources"].append(lk["url"])
                        rec["title"] = rec["title"] or rec["oshwa"]["title"]
            all_text = " ".join(x for x in (rec["summary"], rec["board_text"], rec["repo_text"], rec.get("other_docs_text"),
                                            (rec.get("oshwa") or {}).get("text"),
                                            (rec.get("product_page") or {}).get("text")) if x)
            if rec.get("product_page") and pcbs_per_repo[r["repo"]] == 1:
                rec["board_specific"] = True
            rec["words"] = nwords(all_text)
            rec["grade"] = grade(all_text, rec["board_specific"])
            stats[rec["grade"]] = stats.get(rec["grade"], 0) + 1
            fo.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n_out += 1
    print(n_out, stats)


if __name__ == "__main__":
    main()
