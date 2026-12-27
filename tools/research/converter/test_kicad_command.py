# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from kicad_command import kicad_cli


@pytest.mark.parametrize('cli,wrap,want', [
    (None, None, ['kicad-cli']),
    (None, '', ['kicad-cli']),
    (None, '/h/kicad-exec apptainer /h/kicad', ['/h/kicad-exec', 'apptainer', '/h/kicad', 'kicad-cli']),
    ('flatpak run --command=kicad-cli org.kicad.KiCad', 'ignored', ['flatpak', 'run', '--command=kicad-cli', 'org.kicad.KiCad'])])
def test_kicad_is_found_however_it_is_installed(monkeypatch, cli, wrap, want):
    for k, v in (('HASLAM_KICAD_CLI', cli), ('HASLAM_KICAD_WRAP', wrap)):
        monkeypatch.delenv(k, raising=False)
        if v is not None:
            monkeypatch.setenv(k, v)
    assert kicad_cli() == want


def test_a_path_with_spaces_is_one_word(monkeypatch, tmp_path):
    exe = tmp_path/'Program Files'/'kicad-cli'
    exe.parent.mkdir()
    exe.touch()
    monkeypatch.setenv('HASLAM_KICAD_CLI', str(exe))
    assert kicad_cli() == [str(exe)]
