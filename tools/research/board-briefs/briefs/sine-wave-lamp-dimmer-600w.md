# Sine-wave dimmer, single channel, 600 W, 230 V tungsten

**Purpose.** Dim filament lamps in recording studios and on film sets without filament sing or buzz in the audio. The phase-cut dimmers now in use do both: every half-cycle has a steep edge, the filament rings with it and microphone cabling picks it up. Replacement unit must feed the lamp a reduced but clean sine wave.

**Approach expected.** Chop the mains at high frequency, filter, deliver the average. A direct AC-AC chopper is the assumed route. Another topology is acceptable if it meets the numbers below and does not distort the mains current.

**Supply.** 207 to 253 V, 50 Hz, from a 16 A socket. Plug is reversible, so live and neutral may be swapped. Location mains is poor: flat-topped, notched by other dimmers, sometimes from a generator. 120 V operation not needed.

**Load.** Filament lamps only, 40 to 600 W total, 2.6 A rms at nominal voltage. Lead up to 10 m, unscreened, often next to microphone cables. No transformers, no LED lamps.

- Cold tungsten is about one fifteenth of its hot resistance. A cold 600 W lamp commanded straight to 100 % must come up without tripping the unit or the breaker. A fraction of a second of warm-up is fine.
- Filaments sometimes arc and short when they fail. Unit must survive a shorted output at any setting, at any point on the mains cycle, and stay off until reset.
- Lamp may be plugged in or pulled out while live. No overvoltage on the open output.

**Performance.**

| Item | Requirement |
|---|---|
| Output range | 0 to 100 %, reaching at least 95 % of input voltage |
| Chopping frequency | above 48 kHz; the recorders run at 96 kHz sampling |
| Chopping residue on lamp lead | below 1 V rms at full input |
| Efficiency at 600 W | 97 % or better |
| Acoustic | nothing audible at 30 cm in a quiet room |
| Conducted emissions | designed to pass EN 55015, which starts at 9 kHz |

Note on the last line: the chopping fundamental falls inside the regulated band. The input filter is a main part of the job, not an afterthought. No fan permitted.

**Control.** DMX512 in and through, 5-pin XLR on the panel, address settable without a computer. On lost DMX, hold the last level until the panel knob is moved; the knob then has control until DMX returns. Fades must look continuous at the bottom end; 256 raw steps are visible on a slow fade, so smooth between them. A small microcontroller is expected; firmware is ours, any common family with a debug header. One indicator each for power, DMX and fault.

DMX lines, knob and anything else a person can touch need reinforced insulation from the mains. The output counts as live at 0 %, and with either plug orientation. If control power or firmware dies, the output goes off.

**Known difficulties.**

- An AC chopper has no diode that freewheels in both polarities. Overlap between switches shorts the line; a gap leaves the inductor current with nowhere to go.
- Safe commutation depends on knowing the polarity. Near zero crossing, on the mains described above, polarity is ambiguous. That region decides whether the design is reliable. It must also stay smooth: a disturbance there every 10 ms is a 100 Hz buzz, which is what the customer is paying to remove.
- A fault trip interrupts inductor current at its worst value.
- Several gate drives float on nodes that swing by the full mains peak at the chopping rate, beside the current and voltage sensing that commutation relies on.
- Losses at full load approach 19 W in a sealed case.

**Mechanical.** Existing extruded aluminium case, earthed, fins on the outside of one long wall. Internal floor 200 x 130 mm, 50 mm clear height. Power devices bolt to the finned wall. Mains inlet and lamp outlet wire to terminals at one end; DMX, knob and indicators at the other. Ambient 0 to 40 °C. Unit gets carried around and dropped, so heavy magnetics need more than solder holding them.

**Open.** Switch technology, commutation scheme, chopping frequency within the limit, magnetics, isolated supplies, sensing, layer count. Assume the inductor may be a wound-to-order part.

**Out of scope.** Multi-channel racks, remote device management, dimming anything with electronics in it.
