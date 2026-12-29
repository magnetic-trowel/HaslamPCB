<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# HaslamPCB

Describe a circuit board and get a placed, routed and checked KiCad board, plus the files to order it. Or give it a board
you already have and find out where the copper loses power or drops voltage, and what to change.

Your assistant writes the circuit and explains the choices. HaslamPCB, a free and open-source program on your own computer,
does the layout and the calculations. It weighs currents, heat and noise, not just whether the lines connect.

**This is a beta. Have someone who knows electronics check a board before you order it.** We have not yet built and measured
a board made with it.

## What you can ask

- "Design a 40 x 30 mm USB-C powered board with a temperature sensor and an ESP32-C3. I want five, assembled by JLCPCB."
- "The parts are placed on `my-board.kicad_pcb` but nothing is routed. Route it and tell me what is left."
- "Review `power-stage.kicad_pcb`. The input carries 3 A. Where does it lose the most, and what should I widen?"

## The two skills

| Skill | What it does | What it needs |
|---|---|---|
| `design-pcb` | Takes a description, or a KiCad board without tracks, to a finished KiCad board and files in JLCPCB's format | The full installation below |
| `review-pcb` | Measures connections, current, voltage drop and copper loss on a saved KiCad board, and proposes changes | Python 3.11 or newer and a small package. No KiCad, no network connection |

A small board takes minutes and a large one hours. A switching power supply can take several hours.

## Installation

In Claude Code: `/plugin install haslam --marketplace magnetic-trowel/HaslamPCB`

The skills are instructions for your assistant. The programs they use are installed separately, and the assistant asks first.

**To design boards** you need Ubuntu 22.04 or 24.04 on an Intel or AMD processor. On Windows 10 or 11, use Ubuntu under
WSL 2. Allow 5 to 10 GB of disk space. Other systems can use the
[Docker image](https://github.com/magnetic-trowel/HaslamPCB#docker), which we have not tested on a Mac.

```bash
git clone https://github.com/magnetic-trowel/HaslamPCB ~/HaslamPCB
cd ~/HaslamPCB
bench/scripts/setup.sh --all
```

**To review boards** only, build the small package from the same repository:
[instructions](https://github.com/magnetic-trowel/HaslamPCB/blob/main/tools/review/README.md).

## What it runs, downloads and sends

- **Setup** downloads KiCad 10 (from its Ubuntu package archive, or its Docker image), the Freerouting router, a Java kit and
  Python packages. It asks for your password only to install system packages, and works without it by keeping KiCad in your
  home folder. Its own files go in `~/.cache/haslambench` and the `HaslamPCB` folder.
- **Designing a board** runs KiCad, the router and HaslamPCB on your computer. It looks up parts, stock, footprints and data
  sheets at JLCPCB, LCSC, EasyEDA and chip makers' sites. Those requests contain part numbers and values, not your board.
- **Reviewing a board** makes no network requests.
- **Nothing is ordered.** You get files, and you place the order yourself.

### Privacy

HaslamPCB has no accounts and no server, and its authors receive nothing about you or your boards. The sites named above see
the requests made to them, under their own policies. What your assistant reads or writes in the conversation is handled by
the assistant's provider.

## Limits

- It works best on 2-layer and simple 4-layer boards: sensors, microcontrollers, small power supplies.
- It can get the circuit wrong. The automatic checks miss most mistakes on unfamiliar circuits.
- Large, dense boards often end up with connections left to route. It tells you which.
- It doesn't match lengths or route coupled pairs for DDR memory or fast USB.
- Don't rely on it for mains voltage, large batteries, vehicles, or anything that could hurt someone.

## If something goes wrong

- **Setup fails or a tool is missing:** in the `HaslamPCB` folder, run
  `source bench/.venv/bin/activate && haslambench doctor --pipeline`. It names each missing piece.
- **It is very slow on Windows:** keep the folder in Ubuntu's home folder, not under `/mnt/c`.
- **A bad board, or a problem you can't solve:** [open an issue](https://github.com/magnetic-trowel/HaslamPCB/issues/new/choose).
  Bad boards are especially useful to us.

## License

The code is GPL-3.0-or-later. Boards you design with it are yours.
[Details](https://github.com/magnetic-trowel/HaslamPCB/blob/main/LICENSING.md)
