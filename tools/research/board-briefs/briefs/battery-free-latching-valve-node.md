# Battery-free solar node for one latching irrigation valve

**Purpose.** Open and close a DC latching valve at a field edge, by radio, with no battery to replace. Installed by growers on a post and left for ten years. Replaces units that eat a 9 V battery each season.

**Power in.** Small panel on the lid, 6 V nominal, 1 W, about 7.5 V open circuit when cold. Must start from completely empty storage with no help, in weak winter light.

**Storage.** Two 22 F, 2.8 V supercapacitors in series on the board. Working ceiling 5.0 V for the pair: cells held near their rating age fastest. Neither cell may exceed its share, including after years of drift.

**Actuator.** One valve, two wires, up to 10 m of cable. Polarity decides open or close. Two field variants, selected at installation:

| Valve | Peak current | Longest pulse |
|---|---|---|
| 9 V | 1.5 A | 100 ms |
| 24 V | 0.5 A | 100 ms |

With new cells, full voltage and current required with storage anywhere between 5.0 V and 2.9 V, even at −20 °C. At the low end that is 5 to 7 A out of the capacitors, which sag under it. Detect a broken or shorted valve wire.

**Radio and logic.** ESP32-C3 module; our firmware exists. Wakes every ten minutes, exchanges one short 2.4 GHz message without joining a Wi-Fi network (about 40 mJ), sleeps. Inputs: one pulse-output water meter (dry contact, up to two pulses a second, every one counted during sleep; it may stop closed) and storage voltage. Programming header, no USB socket. Reset button and a status LED that lights only on request.

**Endurance.** Three days with no light, normal messages throughout and ten valve pulses in that time. The usable energy is about 90 J with new capacitors, so sleep current matters: 10 µA or less for the whole board, not counting the leakage of the cells themselves.

**Known failure, do not repeat.** On a published design of this type, the boost converter dropped out of regulation once storage fell below 2.7 V. The H-bridge was left beneath its minimum supply after a pulse and stayed stuck, drawing over 250 µA. That alone empties the store. Between pulses the valve section must be off in fact, whatever state its chips think they are in, and at any storage voltage from zero upwards.

**Safe state.** An open valve with a dead node floods a field. Requirements:

- No open pulse unless enough energy remains for the close pulse that follows it.
- If storage reaches the limit with the valve open, close first, then stop using the valve.
- No valve movement during power-up, brown-out, slow recovery at dawn or processor reset.

Below 2.9 V the radio should keep reporting as long as it can.

**Environment.** Sealed plastic box in sun, −20 to +60 °C, condensation likely. Long field wiring means nearby lightning surges on valve and meter terminals. Protection there must not leak enough to spoil the sleep budget. The radio must work with the panel mounted directly above the board, and a valve pulse must not reset the processor.

**Yours to decide.** Charging method, cell balancing, converter arrangement, bridge, how the valve section is isolated, board size. Two layers preferred.

**Not included.** Gateway, receiver, box, solar panel.
