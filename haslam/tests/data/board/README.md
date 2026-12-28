# Test fixture board

`fixture.kicad_pcb` (with `.kicad_pro`, `.kicad_dru` and `fixture.pcbnew.json`, pcbnew's extraction of the same board) is a synthetic 4-layer KiCad 10 board made by this project for the loader tests (commit 64a6858, 2026-10-22). Its footprints come from a made-up `haslam_test:` library and its rules are invented; it is not derived from any third-party design. Licence: GPL-3.0-or-later, as the rest of the repository (`REUSE.toml`).

`zones_one_uuid_no_wait.kicad_pcb` is a synthetic 2-layer board of this project too: four zones with one uuid, none of which waits for another in KiCad's zone filler (`test_board_pcbnew_io.py`). Same licence.
