# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from stage_host_input import prepare


@pytest.mark.parametrize("locked", [True, False])
def test_host_input_preserves_source_and_project(tmp_path, locked):
    src = tmp_path / "demo.kicad_pcb"
    original = f"""(kicad_pcb (version 20240108) (generator "test")
    (layers (0 "F.Cu" signal) (31 "B.Cu" signal))
    (net 1 "rail")
  (segment (start 1 1) (end 2 2) (width 0.2) (layer "F.Cu") (net 1)
        (locked {'yes' if locked else 'no'}) (uuid "00000000-0000-4000-a000-000000000001"))
  (via (at 2 2) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1)
        (uuid "00000000-0000-4000-a000-000000000002"))
    )"""
    src.write_text(original)
    project = src.with_suffix(".kicad_pro")
    project.write_text("{}")
    dest = tmp_path / "fresh"
    if locked:
        with pytest.raises(ValueError, match="replaceable"):
            prepare(src, dest)
        assert not dest.exists()
    else:
        out = prepare(src, dest)
        assert "(segment" not in out.read_text() and "(via " not in out.read_text()
        assert out.with_suffix(".kicad_pro").read_bytes() == project.read_bytes()
        with pytest.raises(FileExistsError):
            prepare(src, dest)
    assert src.read_text() == original
