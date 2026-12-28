# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Numbers of a data sheet page with the printed column (min, typ, max) that each of them stands under.

ruled.py reads tables whose cells have rules on all sides. Most logic data sheets rule the rows only, so here a number belongs to the
nearest MIN, TYP (or NOM) or MAX heading above it, by position, and a page may hold several groups of these headings (25 C, -40 to 85 C,
SN54, SN74). `rows` gives every line of a page with its numbers, their column and the words printed above that column.
"""
import functools
import html
import re
import subprocess

NUM = re.compile(r'[±+\-]?\d+(?:\.\d+)?$')
HEAD = {'min':'min','typ':'typ','nom':'typ','max':'max'}
TITLE = re.compile(r'(\d+(\.\d+)*\.? )?(absolute max|recommended op|electrical char|switching char|operating char|dynamic char|static char|timing req|limiting val|dc elec|ac elec|'
                   r'noise char|thermal info|esd rat|handling rat|package char|maximum rat|typical char|dc char|ac char|analog )',re.I)
ORDER = {'min':0,'typ':1,'max':2}
REACH = 26                      # points between a number and the middle of its heading


def plain(t):
    return re.sub('[−–‐—]','-',t).replace('μ','µ').replace('º','°')


@functools.lru_cache(4096)
def lines(pdf,page):
    """[(y, [(left, y, right, word)])] from top to bottom; subscripts within 2.6 points of a line join it."""
    x = subprocess.run(['pdftotext','-bbox','-f',str(page),'-l',str(page),str(pdf),'-'],capture_output=True,check=True).stdout.decode('utf-8','replace')
    found = [(float(m[1]),(float(m[2])+float(m[4]))/2,float(m[3]),plain(html.unescape(m[5]))) for m in
             re.finditer(r'<word xMin="([\d.-]+)" yMin="([\d.-]+)" xMax="([\d.-]+)" yMax="([\d.-]+)">(.*?)</word>',x)]
    out = []
    for w in sorted(found,key=lambda w:(w[1],w[0])):
        for l in reversed(out[-6:]):
            if abs(l[0]-w[1])<2.6:
                l[1].append(w)
                break
        else:
            out.append([w[1],[w]])
    return [(y,sorted(ws)) for y,ws in sorted(out,key=lambda l:l[0])]


def _chunks(ws):
    out = []
    for w in ws:
        if out and w[0]-out[-1][1]<6:
            out[-1][1] = w[2]
            out[-1][2] += ' '+w[3]
        else:
            out.append([w[0],w[2],w[3]])
    return out


def _above(ls,y,c):
    """The words printed over the column with middle c, up to 34 points above its heading."""
    out = []
    for z,ws in ls:
        if 0<y-z<34:
            q = min((q for q in _chunks(ws) if not re.match(r'(?i)(parameter|test|unit|symbol|over |www|copyright|submit)|.*(typical val|unless|referenced|circuit)',q[2])),
                    key=lambda q:max(q[0]-c,c-q[1],0),default=None)
            if q and q[0]-45<c<q[1]+45:
                out.append(q[2])
    return ' '.join(out)


@functools.lru_cache(4096)
def rows(pdf,page):
    """[dict(page, y, text, whole, title, groups)] of a page's lines. groups: [{min, typ, max: printed number, head: words above}], one
    for each set of headings from left to right that has a number on this line. text: the line without these numbers."""
    ls = lines(pdf,page)
    cols,title,out = [],'',[]
    for y,ws in ls:
        whole = ' '.join(w[3] for w in ws)
        heads = [(w,HEAD[k]) for before,w in zip([None,*ws],ws) if not (before and re.fullmatch('[ftVI]|.*=',before[3])) and (k := re.sub(r'(\.|\(\d\)|\[\d\]|†|‡)+$','',w[3]).lower()) in HEAD]
        if (TITLE.match(whole) and len(whole)<130 and '....' not in whole) or re.match(r'Table \d+\. ',whole):
            title = whole[:90]
        if heads and (len(heads)>1 or len(ws)<9):
            cols = []
            for w,k in heads:
                c = (w[0]+w[2])/2
                if not cols or ORDER[k]<=ORDER[cols[-1][1]]:
                    n = cols[-1][2]+1 if cols else 0
                cols.append((c,k,n,_above(ls,y,c)))
            continue
        groups,text = {},[]
        for w in ws:
            c = (w[0]+w[2])/2
            q = min(cols,key=lambda q:abs(q[0]-c),default=None)
            if q and NUM.match(w[3]) and abs(q[0]-c)<REACH and c>cols[0][0]-REACH:
                g = groups.setdefault(q[2],dict(head=' '.join(dict.fromkeys(x[3] for x in cols if x[2]==q[2] and x[3]))))
                g.setdefault(q[1],w[3])
            else:
                text.append(w[3])
        out.append(dict(page=page,y=y,text=' '.join(text),whole=whole,title=title,groups=[g for _,g in sorted(groups.items())]))
    return out
