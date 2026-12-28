# 1200 A battery-tab weld switch, pulse ended by energy

**Purpose.** Switch and controller for resistance-welding nickel strip (0.1 to 0.3 mm) onto 18650 and LFP cells. Sits between a strong DC source and two hand-held probes. The operator sets joules. The board closes the switch, integrates what goes into the weld, and opens when the set energy is reached. If a weak source cannot deliver it within 100 ms, stop there and say so. Timer-only welders give one good spot and one burnt hole at the same setting, because probe contact changes every time.

**User.** One-person pack repair bench. Several hundred welds on a busy day.

**History.** Two earlier timer welders died the same way: MOSFETs shorted at turn-off within a few welds, after a move to a better battery and thicker cable. The second also reset its controller on long pulses. Neither fault is acceptable here.

**Source.** One of: 3S LiPo, 12 V car battery, or an ultracapacitor bank charged to about 9 V. Open-circuit range 6 to 15 V. During a pulse the terminals can sag to 4 V and stay there for the full pulse, up to 100 ms. There is no separate logic supply; everything runs from this input. A 300 A ANL fuse sits in the positive lead, off the board.

**Weld path**

| Item | Value |
|---|---|
| Weld current | 1200 A design, set by source and cable resistance, not regulated |
| Overcurrent trip | 1800 A, open the switch at once |
| Pulse length | 1 to 100 ms, normally about 20 ms |
| Set energy | 5 to 150 J |
| Repeat rate | one 40 J weld every 2 s, continuous; a 150 J weld every 10 s |
| Total cable | up to 2 m of 10 mm², up to 2 µH |

Copper bars will be machined here and bolted to the board; assume bars carry the current from lug to lug and the board only has to feed the devices between them. Show where the bars land and the hole pattern. Lugs are M6. The transistors must share the current without hand matching.

**Turn-off.** At 1200 A, 2 µH holds 1.4 J, and the source keeps pushing while the current decays, so the clamp absorbs more than that. At a trip it is over 3 J. That energy arrives in a hundred microseconds or so, on every weld. The 2 µH is split about evenly between the battery leads and the probe leads. State where the energy goes, and the temperature rise of whatever takes it.

**Metering.** Energy means energy at the probe tips. A thin sense pair can be run to the probe holders if it helps; otherwise a calibration with the probes shorted is acceptable. Target: 5 % absolute, 2 % repeatability on pulses of 5 ms and longer. The weld itself is only a milliohm or so. Current changes at up to about 10 A per microsecond right next to the measurement, and a few nanohenries of shared or enclosed path reads as large as the real signal.

**Trigger.** Foot switch on a 2 m two-wire cable that will lie across the weld cables. It must not false-trigger. Optional auto mode: fire a settable delay after both probes touch the strip. One trigger, one pulse; release needed before the next.

**Controls.** Small OLED, rotary encoder, buzzer. After each weld show joules, milliseconds, average amps. Any common microcontroller; USB or a serial header for updates.

**Safe state**

- Switch off during power-up, reset, firmware crash, or a sagging gate supply. A half-driven gate at 1200 A destroys the parts, so the gate supply must hold through a 100 ms pulse at 4 V input, or the pulse must end early and cleanly.
- A limit independent of firmware ends any pulse by 150 ms.
- No welding above a safe switch temperature. Sense it at the transistors, not in a cool corner.
- A shorted transistor means the probes are live all the time. Detect it whenever idle and sound the buzzer.
- Battery connected backwards: controller side must survive and show it. I first connect through a 5 A fuse to check polarity, then fit the main one.

**Mechanical.** Board no larger than 120 x 100 mm, bars included. Weld lugs on one long side, controls and foot switch on the opposite side. Open bench, 10 to 35 °C, metal dust and sparks about, so no exposed logic pins facing the probes. Heavy copper is fine if it earns its cost; I would sooner pay for thicker bars.

**Open.** Transistor type and count, high- or low-side switching, clamp scheme, current sensing method, gate supply.

**Not wanted.** Charger for the source, wireless, double-pulse modes beyond what firmware can add later.
