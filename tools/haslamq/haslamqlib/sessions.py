# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which Claude Code session owns which jobs.

Many sessions share the queue. Each job records the session that submitted it ($HASLAMQ_SESSION, else
$CLAUDE_CODE_SESSION_ID, which Claude Code sets in every shell it runs). That session alone looks after the job:
it waits on it (`haslamq wait` covers all of a session's jobs), retries, cancels and analyses it. Another session doing
so would have to rebuild the context the owner already has, which costs tokens and risks two sessions acting on one
experiment. Another session that learns something the owner should know leaves a note (`haslamq note`), which the owner
reads the next time its wait returns, instead of interrupting it with a message.
"""
import glob
import json
import os
import re
import subprocess
import sys
import time

NOTE_PREFIX = "session:"   # events.owner of a note addressed to a session
LIVE_S = 7 * 86400         # a session seen this recently is live: its name is its own
# Labels (owner, tag, job name, session name and id) are printed bare in what sessions are told, so they are one token:
# no spaces, newlines or brackets, nothing that could end a dispatcher block or pass for "the user (operator)".
NOT_LABEL, LABEL_MAX = re.compile(r"[^A-Za-z0-9_.:@/+-]+"), 200


def ident(s, what):
    """`s` if it is a valid label, else exit naming the rule. Called where labels are written."""
    if s is not None and (not s or len(s) > LABEL_MAX or NOT_LABEL.search(s)):
        sys.exit(f"haslamq: {what} {s!r}: use only letters, digits and _ . : @ / + - (at most {LABEL_MAX})")
    return s


def current_session():
    """The session running this command, or None outside Claude Code (then jobs are owned by --owner only)."""
    return ident(os.environ.get("HASLAMQ_SESSION") or os.environ.get("CLAUDE_CODE_SESSION_ID") or None, "session id")


def transcript_title(sid, root=None):
    """A session's display name from its Claude Code transcript (its custom title or agent name) made a label, or None."""
    root = root or os.path.expanduser("~/.claude/projects")
    for p in glob.glob(os.path.join(root, "*", f"{sid}.jsonl")):
        try:
            out = subprocess.run(["grep", "-ho", r'"\(customTitle\|agentName\)":"[^"]*"', p],
                                 capture_output=True, text=True, timeout=20).stdout.split("\n")
        except (OSError, subprocess.TimeoutExpired):
            continue
        names = [re.sub(r'^"\w+":"|"$', "", x) for x in out if x]
        name = NOT_LABEL.sub("-", names[-1])[:LABEL_MAX].strip("-") if names else ""
        if name:
            return name
    return None


def address(sid, root=None):
    """The name other Claude sessions message `sid` by (SendMessage `to`, as ListAgents lists it), or None when it is
    not running on this host. Claude Code keeps one file per running session, ~/.claude/sessions/PID.json, with its
    sessionId and name ($HASLAMQ_CC_SESSIONS overrides the folder). Read at each use: Claude Code renames a session
    (a derived name such as user-17 first, an automatic title later), and a session id alone reaches nobody.
    Control characters and brackets are dropped, so the name cannot end or forge a dispatcher block line."""
    best = None
    for p in glob.glob(os.path.join(root or os.environ.get("HASLAMQ_CC_SESSIONS")
                                    or os.path.expanduser("~/.claude/sessions"), "*.json")):
        try:
            with open(p) as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and d.get("sessionId") == sid and isinstance(d.get("name"), str):
            t = d.get("nameSince") or d.get("updatedAt") or 0
            if best is None or t > best[0]:
                best = (t, d["name"])
    name = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f()\[\]|=]", " ", best[1])).strip()[:LABEL_MAX] if best else ""
    return name or None


def register(c, sid, name=None):
    """Know a session: its name from `name`, else from its transcript, else its id's first 8 characters. A name is one
    session's while it is live (seen within LIVE_S): notes and dispatcher blocks addressed to it must reach that one."""
    if not sid:
        return
    row = c.execute("SELECT name FROM sessions WHERE id=?", (sid,)).fetchone()
    if row and not name:
        c.execute("UPDATE sessions SET seen=? WHERE id=?", (time.time(), sid))
        return
    taken = lambda n: c.execute("SELECT 1 FROM sessions WHERE id!=? AND lower(name)=lower(?) AND seen>?",
                                (sid, n, time.time() - LIVE_S)).fetchone()
    if name is None:
        name = transcript_title(sid)
        name = name if name and not taken(name) else sid[:8]
    elif taken(ident(name, "session name")):
        sys.exit(f"haslamq: session name {name!r} belongs to another live session; choose another")
    c.execute("INSERT INTO sessions(id,name,seen) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,"
              "seen=excluded.seen", (sid, name, time.time()))


def label(c, sid):
    if not sid:
        return "(no session)"
    row = c.execute("SELECT name FROM sessions WHERE id=?", (sid,)).fetchone()
    return row[0] if row else sid[:8]


def resolve(c, target):
    """A session id from a session name, an id or id prefix, or an owner (the session that submitted its jobs)."""
    t = target.strip()
    row = c.execute("SELECT id FROM sessions WHERE id=? OR lower(name)=lower(?) ORDER BY id=? DESC, seen DESC LIMIT 1",
                    (t, t, t)).fetchone()   # an id before a name; of sessions once named alike, the live one
    if row:
        return row[0]
    pref = [sid for (sid,) in c.execute("SELECT id FROM sessions") if len(t) >= 6 and sid.startswith(t)]
    if len(pref) == 1:
        return pref[0]
    row = c.execute("SELECT session FROM jobs WHERE owner=? AND session IS NOT NULL ORDER BY id DESC LIMIT 1",
                    (t,)).fetchone()
    return row[0] if row else None


def others(rows, me):
    """The jobs among `rows` that another session submitted."""
    return [j for j in rows if j["session"] and me and j["session"] != me]


def waiting_sessions(proc="/proc"):
    """{session id: pid} of `haslamq wait` processes now blocking (a session listening for its jobs)."""
    out = {}
    for p in os.listdir(proc):
        if not p.isdigit():
            continue
        try:
            with open(f"{proc}/{p}/cmdline", "rb") as f:
                argv = f.read().split(b"\0")
            if not any(a.endswith(b"haslamq") or a.endswith(b"haslamq.py") for a in argv) or b"wait" not in argv:
                continue
            with open(f"{proc}/{p}/environ", "rb") as f:
                env = dict(x.split(b"=", 1) for x in f.read().split(b"\0") if b"=" in x)
        except OSError:
            continue
        sid = (env.get(b"HASLAMQ_SESSION") or env.get(b"CLAUDE_CODE_SESSION_ID") or b"").decode()
        if sid:
            out[sid] = int(p)
    return out


def quarter(done, total, every):
    """The progress step a campaign has reached: done/total in steps of `every` percent (0: none)."""
    if not every or not total:
        return 0
    return int(100 * done / total // every)
