# HaslamPCB

**Describe a circuit board. Get a placed, routed and checked KiCad board, plus the files to order it.**

![A sensor board rendered in KiCad: sixteen footprints for temperature sensors below a milled slot, power supply above it](tools/research/llm-design/designs/bme280-array/fab/bme280-array-iso.png)

*Sixteen temperature sensors on one port, with a milled slot to keep the power supply's heat away from them. Written as
code by an LLM, placed and routed by haslam. [How it was designed](tools/research/llm-design/designs/bme280-array/DESIGN.md).
It has not been built yet.*

> **Are you an LLM or coding agent?** Skip this page. To design a board, read
> [docs/agents/design-a-board.md](docs/agents/design-a-board.md). To review or improve a saved layout,
> use the [offline review skill](plugins/haslam/skills/review-pcb/SKILL.md). To change haslam itself, read
> [docs/agents/improve-haslam.md](docs/agents/improve-haslam.md).

## How it works

1. **You describe the board**: what it does, what powers it, how big it can be.
2. **Your AI assistant writes the circuit** as a short Python file. You can also write it yourself.
3. **Haslam does the layout.** It checks the circuit, draws the schematic, places the parts and routes the tracks. It
   takes currents, heat and noise into account, not just whether the lines connect.
4. **You get a normal KiCad project** to open, inspect and edit, and files in JLCPCB's format.

Haslam never calls an AI model. It is free, open source, and runs on your own computer.

## Try it

### Help a coding agent lay out and review a PCB offline

Give the agent the [review-pcb skill](plugins/haslam/skills/review-pcb/SKILL.md).
Use the [portable folder](tools/review/README.md#one-folder-for-an-agent)
with Python 3.11+, NumPy, SciPy 1.12+ and Shapely 2.1+. It works without
installing HaslamPCB or KiCad. For example, replace `haslam-review` below
with `python -I /path/to/review-pcb/scripts/haslam-review.pyz`.
The [wheel](tools/review/README.md) provides the installed command.

On a blank board, ask the agent to preserve the mechanical interfaces,
identify each critical pin pair and propose a floorplan. The reviewer can
fit it, check pin escapes and offer alternatives. Route copies with the
host or supply explicit paths. Compare the actual saved copper before
choosing a placement. On an existing layout, start with

```sh
haslam-review board.kicad_pcb --two-pad --summary
```

The agent supplies the circuit intent and operating currents. Haslam computes
where current flows, which paths lose power or drop voltage, and what copper
changes might help. Ask for one next step or compare several alternatives.
The program can stage a separate board. Refill pours and verify native design
rules and mechanics in an editor before accepting a change.

With known currents and critical nets, use the [load and check format](plugins/haslam/skills/review-pcb/references/checks.md).

```sh
haslam-review board.kicad_pcb --loads loads.json --checks checks.json --pitch 0.5 --refine --assist > run.json
haslam-review --report run.json --handoff
```

The saved report keeps the detailed measurements local. The agent can
ask for a single action, a competing proposal or every measured trade-off.
For a [switching converter](plugins/haslam/skills/review-pcb/references/switching.md),
give the agent the on and off paths, waveform, component data and any
uncertain operating conditions. It can compare copper heating and switch
node charging alongside voltage drop and pickup, including alternative
bypass paths. See the [DC](docs/research/physics/review-r8.md) and
[switching](docs/research/physics/review-r9.md) comparisons with unaided
edits and human layouts for the accuracy, runtime and limits of the screen.

### Run the full design pipeline

Haslam runs on Windows and Linux. Docker support on Mac is untested.

| Your computer | How to run it |
|---|---|
| **Windows 10 or 11** | Install Ubuntu with `wsl --install -d Ubuntu-24.04` in PowerShell, open it, and follow the steps below there. |
| **Ubuntu 22.04 or 24.04** | Follow the steps below. |
| **Mac, or another Linux** | Use [Docker](#docker). We have not tested it on a Mac yet. Apple chips have to emulate an Intel processor, so expect it to be slower. |

```bash
git clone https://github.com/magnetic-trowel/HaslamPCB
cd HaslamPCB
bench/scripts/setup.sh --all     # installs KiCad 10, the router and the Python packages
./quickstart.sh                  # lays out a small USB LED board
```

On a 4-core cloud machine, on Windows or Linux, the setup took about 5 minutes and the board 7 to 9. Then open
`haslam-work/quickstart/routed/usb-led.kicad_pcb` in KiCad.

On Windows, keep the `HaslamPCB` folder in Ubuntu's own home folder, not under `/mnt/c`, which is much slower. You can open
the results with KiCad for Windows: Ubuntu's files appear under **Linux** in File Explorer.

### Design your own board with Claude Code

Install the plugin once, inside Claude Code:

```
/plugin install haslam --marketplace magnetic-trowel/HaslamPCB
```

Then ask for what you want, for example:

> Design a 40 x 30 mm USB-C powered board with a temperature sensor and an ESP32-C3. I want five, assembled by JLCPCB.

Other coding agents work too: point them at [docs/agents/design-a-board.md](docs/agents/design-a-board.md).

### Lay out a board you already have

If your schematic is done and the parts are on an unrouted KiCad board:

```bash
tools/research/llm-design/synth/scripts/layout.sh my-board.kicad_pcb my-board-routed 1
```

Your file is not changed. The result goes in `my-board-routed/`. This takes minutes for a small board and hours for a large one.

### Docker

```bash
docker run --rm -it --platform linux/amd64 -v "$PWD:/work" ghcr.io/magnetic-trowel/haslampcb
./quickstart.sh /work/quickstart
```

The result appears in `quickstart/` in your current folder.

## What to expect

This is a beta. **Have someone who knows electronics check a board before you order it.**

- **It works best on** 2-layer and simple 4-layer boards: sensors, microcontrollers, small power supplies.
- **It can get the circuit wrong.** The automatic checks catch some mistakes, but miss most of them on unfamiliar circuits.
- **Large, dense boards often end up with connections left to route.** Haslam tells you which.
- **It doesn't match lengths or route coupled pairs for high-speed signals** such as DDR memory or fast USB.
- **Don't rely on it for** mains voltage, large batteries, vehicles, or anything that could hurt someone.
- **We have not yet built and measured a board made with it.** If you do, please tell us how it went.

## Help and feedback

- [Ask a question or show your board](https://github.com/magnetic-trowel/HaslamPCB/discussions)
- [Report a problem, or a bad board](https://github.com/magnetic-trowel/HaslamPCB/issues/new/choose). Bad boards are especially useful to us.
- [Contribute](CONTRIBUTING.md). Changes are accepted when they measurably improve real boards: [how that works](docs/agents/improve-haslam.md).
- [Read the research](docs/INDEX.md) behind it, including what didn't work.

## License

The code is [GPL-3.0-or-later](LICENSE). Boards you design with it are yours. Docs, data and other material have more
permissive licenses: see [LICENSING.md](LICENSING.md).
