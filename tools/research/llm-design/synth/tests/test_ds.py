# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslamsynth.ds: section and grep over pdftotext output; the PDF link in an LCSC viewer page (no network)."""
from types import SimpleNamespace

import pytest

from haslamsynth import ds, fetch

TEXT = """Contents
6.1 Absolute Maximum Ratings ........................ 5
6.2 ESD Ratings .................................... 5
\f
6     Specifications
6.1   Absolute Maximum Ratings
                       MIN     MAX    UNIT
VDD                   -0.3      20      V
(1) Stresses beyond those listed under Absolute Maximum Ratings may cause damage.
6.2   ESD Ratings
HBM                            2000   V
\f
7     Detailed Description
IDD   Supply current   6   13   uA
"""


def test_section_skips_contents_and_stops_at_next_heading():
    out = ds.section(TEXT, "Absolute Maximum")
    assert len(out) == 1
    page, lines = out[0]
    assert page == 2 and lines[0].strip().startswith("6.1")
    assert any("VDD" in ln for ln in lines) and not any("ESD" in ln for ln in lines)


def test_grep_reports_pages():
    out = ds.grep(TEXT, r"\bIDD\b", context=0)
    assert out == [(3, ["IDD   Supply current   6   13   uA"])]


def test_viewer_page_links_the_pdf(tmp_path):
    pages = {"https://www.lcsc.com/datasheet/x_C1.pdf":
             b'<html><a href="https://static.lcsc.com/pdfjs/web/viewer.html?file=a.pdf">'
             b'<a href="http://plain.example.com/a.pdf">'
             b'<a href="https://datasheet.lcsc.com/datasheet/pdf/abc.pdf?productCode=C1">',
             "https://datasheet.lcsc.com/datasheet/pdf/abc.pdf?productCode=C1": b"%PDF-1.7 ..."}
    c = fetch.Client(root=tmp_path / "cache", sleep=lambda s: None)
    sent = []
    c.transport = lambda method, url, headers, body, timeout: sent.append(url) or (200, {}, pages[url])
    dest = tmp_path / "a.pdf"
    got = ds._fetch("https://www.lcsc.com/datasheet/x_C1.pdf", dest, client=c)
    assert got.startswith("https://datasheet.lcsc.com/") and dest.read_bytes().startswith(b"%PDF")
    assert len(sent) == 2                                     # through the gentle client; http:// links are not taken
    ds._fetch("https://www.lcsc.com/datasheet/x_C1.pdf", dest, client=c)
    assert len(sent) == 2                                     # and from its cache the second time


def _copies(monkeypatch, tmp_path, text):
    """ds.fetch with the parts search and the network replaced: text maps a URL to what pdftotext makes of its PDF."""
    monkeypatch.setenv("HASLAMSYNTH_DS_CACHE", str(tmp_path / "ds"))
    monkeypatch.setattr(ds.datasheet, "lookup", lambda q, client=None: dict(
        mpn=q, lcsc="C1", maker="TI" if q.startswith("LMR") else "Sunlord", url="https://www.lcsc.com/datasheet/x_C1.pdf"))
    asked = []

    def fetch_(url, dest, hops=1, client=None):
        asked.append(url)
        if url not in text:
            raise ValueError("did not return a PDF")
        dest.write_text(url)
        return url
    monkeypatch.setattr(ds, "_fetch", fetch_)
    monkeypatch.setattr(ds.datasheet, "pdftotext", lambda pdf, txt: txt.write_text(text[pdf.read_text()]) and None)
    return asked


LCSC = "https://www.lcsc.com/datasheet/x_C1.pdf"
MAKER = "https://www.ti.com/lit/ds/symlink/lmr38020.pdf"
CHINESE = "LMR38020 " + "同步降压转换器" * 20


def test_an_mpn_is_read_from_the_makers_copy_before_lcscs(monkeypatch, tmp_path):
    """LCSC's copy of the LMR38020 is TI's Chinese edition; `ds` took it without asking the maker (three design runs)."""
    asked = _copies(monkeypatch, tmp_path, {LCSC: CHINESE, MAKER: "LMR38020 4.2-V to 80-V synchronous buck"})
    note = ds.fetch("LMR38020SDDAR", log=lambda *a: None)[2]
    assert asked == [MAKER] and note.endswith(MAKER)


def test_a_chinese_copy_is_used_only_when_nothing_better_answers_and_says_so(monkeypatch, tmp_path):
    _copies(monkeypatch, tmp_path, {LCSC: CHINESE})
    note = ds.fetch("LMR38020SDDAR", log=lambda *a: None)[2]
    assert LCSC in note and "mostly Chinese" in note


def test_a_document_that_never_names_the_part_is_flagged(monkeypatch, tmp_path):
    """LCSC's file for an inductor was the maker's ISO certificate."""
    _copies(monkeypatch, tmp_path, {LCSC: "Certificate of Registration\nQuality Management System"})
    assert "never names SWPA8040" in ds.fetch("SWPA8040S150MT", log=lambda *a: None)[2]


def test_doubts_are_none_for_an_english_datasheet_or_a_scan():
    from haslamsynth.datasheet import doubts
    assert doubts("SWPA 8040S series power inductors 顺络", "SWPA8040S150MT") == [] and doubts(" \f", "X1") == []
    assert doubts("0603WAF series thick film chip resistors", "0603WAF1002T5E") == [
        ("the text names the series 0603WAF but never 0603WAF1002", False)]


CARD = "https://www.example.com/series.pdf"


@pytest.mark.parametrize("mpn, card_text, said", [
    ("0603WAF1002T5E", "0603WAF series thick film chip resistors", "names the series 0603WAF"),
    ("LMR38020SDDAR", CHINESE, "mostly Chinese"),
    ("SWPA8040S150MT", "Wire wound power inductors", "never names SWPA8040"),
])
def test_a_cards_own_datasheet_is_never_replaced(monkeypatch, tmp_path, mpn, card_text, said):
    """The designer chose it: the doubt is said, LCSC's file is not even asked for."""
    asked = _copies(monkeypatch, tmp_path, {CARD: card_text, LCSC: f"{mpn} datasheet"})
    part = SimpleNamespace(ref="U1", value="", fields={}, defn=SimpleNamespace(mpn=mpn, datasheet=CARD, fields={}))
    note = ds.fetch("U1", SimpleNamespace(all_parts=lambda: [part]), log=lambda *a: None)[2]
    assert asked == [CARD] and note.startswith("U1 card datasheet") and said in note


def test_a_series_document_is_the_parts_datasheet(monkeypatch, tmp_path):
    asked = _copies(monkeypatch, tmp_path, {MAKER: "LMR family of buck converters", LCSC: "LMR38020"})
    note = ds.fetch("LMR38020SDDAR", log=lambda *a: None)[2]
    assert asked == [MAKER] and "names the series LMR but never LMR38020" in note
