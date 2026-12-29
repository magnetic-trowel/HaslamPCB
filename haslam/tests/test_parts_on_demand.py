# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""An install without the full part records: names from an index, one record fetched when a board has the part."""
import json
from hashlib import sha256

import pytest

from haslam.parts import board, library

SOURCE = library.ROOT
NAME = "controller/AOZ1280CI.json"


@pytest.fixture
def small(tmp_path, monkeypatch):
    """records.index.json beside a records folder that does not exist; the 'server' is a local folder."""
    server = tmp_path / "server"
    (server / "controller").mkdir(parents=True)
    data = (SOURCE / NAME).read_bytes()
    (server / NAME).write_bytes(data)
    (tmp_path / "records.index.json").write_text(json.dumps(dict(base=server.as_uri() + "/", files={NAME: sha256(data).hexdigest()})))
    monkeypatch.setattr(library, "ROOT", tmp_path / "records")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    caches = library._index, library.at_hand, board._names, board._passive_names, board.passive_path, board.full, board._record, board._read
    for c in caches:
        c.cache_clear()
    yield server
    monkeypatch.undo()
    for c in caches:
        c.cache_clear()


def test_a_record_is_fetched_once_and_gives_the_same_facts(small):
    expected = board.facts(library.load(SOURCE / NAME))
    got = {k: v for k, (v, _) in board.lookup("AOZ1280CI", None).items()}
    assert got and got == {k: v for k, v in expected.items() if k in got}
    (small / NAME).unlink()
    library.at_hand.cache_clear()
    assert board.full("AOZ1280CI")[1]


def test_a_changed_or_missing_record_is_not_used(small, capsys):
    (small / NAME).write_text("{}")
    assert board.full("AOZ1280CI") == ((), False, "") and "wrong checksum" in capsys.readouterr().err


def test_offline_never_fetches(small, monkeypatch, capsys):
    monkeypatch.setenv("HASLAM_PARTS", "offline")
    assert board.lookup("AOZ1280CI", None) == {} and "offline" in capsys.readouterr().err
