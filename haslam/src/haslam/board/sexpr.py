# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fast reader for KiCad S-expressions.

`parse(text)` returns nested lists: the head symbol first, atoms as `str`, quoted
strings unquoted (and unescaped). Numbers stay strings; callers convert what they use.

`strip_blocks(text, heads)` cuts blocks the board model never reads (zone fills,
embedded files) out of the text before tokenizing; on large routed boards they are
most of the bytes. A block's end is found from KiCad's pretty-printing (the closing
parenthesis sits at the opening line's indentation), checked by balanced parenthesis
counts, with an exact scan as the fallback.

Adapted from tools/research/physics/pc_refplane.py (parse, first, kids).
"""
import re

# A '"' opens a quoted string only at the start of a token, as KiCad's DSNLEXER reads it; inside
# an unquoted atom it is an ordinary character (KiCad 5 boards carry fields like `'/"`).
_TOK = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"][^\s()]*')
_PAREN_OR_STR = re.compile(r'"(?:[^"\\]|\\.)*"|[^\s()"][^\s()]*|[()]')
_ESC = re.compile(r'\\(["\\abfnrtv]|x[0-9A-Fa-f]{0,2}|[0-7]{1,3})')
_ESC_MAP = {'"': '"', '\\': '\\', 'a': '\a', 'b': '\b', 'f': '\f', 'n': '\n', 'r': '\r', 't': '\t', 'v': '\v',
            'x': 'x'}

# Blocks no part of the board model reads.
SKIP_HEADS = ("filled_polygon", "fill_segments", "embedded_files")


def unescape(text):
    """The contents of a quoted string as KiCad's DSNLEXER reads them; a backslash before any other
    character stays (`\\'` in a rule condition is for the condition's own parser)."""
    def one(m):
        e = m.group(1)
        return _ESC_MAP[e] if e in _ESC_MAP else chr(int(e[1:], 16) if e[0] == "x" else int(e, 8) & 255)
    return _ESC.sub(one, text)


def parse(text):
    """Parse one S-expression (the first in `text`) into nested lists."""
    stack = []
    cur = []
    push = stack.append
    pop = stack.pop
    for t in _TOK.findall(text):
        if t == "(":
            push(cur)
            cur = []
        elif t == ")":
            done = cur
            cur = pop()
            cur.append(done)
        elif t[0] == '"':
            cur.append(unescape(t[1:-1]) if "\\" in t else t[1:-1])
        else:
            cur.append(t)
    if stack:
        raise ValueError("unbalanced S-expression: missing ')'")
    if not cur or not isinstance(cur[0], list):
        raise ValueError("no S-expression found")
    return cur[0]


def _scan_end(text, a):
    """Exact end (exclusive) of the block opening at text[a] == '('."""
    depth = 0
    for m in _PAREN_OR_STR.finditer(text, a):
        c = m.group(0)     # a quoted string or an atom is skipped whole
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return m.end()
    raise ValueError("unbalanced S-expression block")


def block_end(text, a):
    """End (exclusive) of the block whose '(' is at text[a]."""
    ls = text.rfind("\n", 0, a) + 1
    indent = text[ls:a]
    le = text.find("\n", a)
    le = len(text) if le < 0 else le
    # a block that closes on its own line (a one-line filled_polygon): the next "<indent>)"
    # belongs to a later sibling, and the balanced span to it cut the next zone too
    if indent and not indent.strip() and text.count("(", a, le) > text.count(")", a, le):
        e = text.find("\n" + indent + ")", a)
        if e >= 0:
            e += len(indent) + 2
            if text.count("(", a, e) == text.count(")", a, e):
                return e
    return _scan_end(text, a)


def strip_blocks(text, heads=SKIP_HEADS):
    """Return `text` without the blocks whose head is in `heads`."""
    pat = re.compile(r"\((?:%s)(?=[\s)])" % "|".join(map(re.escape, heads)))
    out, pos = [], 0
    for m in pat.finditer(text):
        a = m.start()
        if a < pos:  # nested in a block already cut
            continue
        out.append(text[pos:a])
        pos = block_end(text, a)
    if not out:
        return text
    out.append(text[pos:])
    return "".join(out)


def kids(node, name):
    """Children of `node` with head `name`."""
    return [c for c in node if type(c) is list and c and c[0] == name]


def first(node, name):
    """First child of `node` with head `name`, or None."""
    for c in node:
        if type(c) is list and c and c[0] == name:
            return c
    return None


def value(node, name, default=None):
    """The first atom of child `name` (e.g. value(fp, 'layer') -> 'F.Cu')."""
    c = first(node, name)
    return c[1] if c is not None and len(c) > 1 else default


def last_value(node, name, default=None):
    """The first atom of the LAST child `name`: where a repeated form overwrites the earlier
    one, as a .kicad_dru rule's second (condition ...) does."""
    cs = kids(node, name)
    return cs[-1][1] if cs and len(cs[-1]) > 1 else default


def flag(node, name):
    """KiCad booleans: `(name yes)`, `(name)` or a bare atom `name` are true."""
    for c in node:
        if type(c) is list:
            if c and c[0] == name:
                return len(c) < 2 or c[1] not in ("no", "false")
        elif c == name:
            return True
    return False
