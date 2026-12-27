# Notification circuit booster, 24 V, four outputs, 6 A total

**Need.** Older school is adding strobes. The existing fire panel's notification output cannot supply them. The booster takes that output as its trigger and powers four new circuits of horns and strobes from its own supply and batteries. Installed by electricians in a locked metal cabinet, then ignored for years. It must report its own faults. Formal listing to the fire alarm standards comes later, but nothing in the design should rule it out.

**Supply in.** Off-board mains transformer, secondary 28 VAC nominal, 60 Hz, 350 VA. Range at the board is 24 VAC loaded on low mains to 34 VAC unloaded on high mains.

**Batteries.** Two 12 V, 7 Ah sealed lead-acid in series, in the same cabinet.

- Float charge about 27.3 V at 25 °C, compensated for temperature. Charge current 0.7 A maximum.
- Changeover on mains loss must not interrupt an alarm in progress.
- Runtime: 24 h standby, then 5 min of alarm at full 6 A. Board draw in battery standby 75 mA or less, supervision included.
- Disconnect at end of discharge. Survive batteries connected backwards.
- Detect missing, open or worn-out batteries, not just low voltage.

**Outputs.** Four two-wire circuits.

- 2 A maximum on any one, **6 A maximum for all four together**. The installer divides the load. If exceeded, say so and keep the bus up as well as possible.
- Standby: reversed polarity through a 10 kohm resistor at the far end of the line. Appliances have a series diode, so they stay silent. Each circuit reports open and short separately.
- Alarm: forward polarity, nominal 24 V. Appliances need 16 to 33 V.
- Wire: up to 100 m of 14 AWG. At 2 A that loses over 3 V, and end-of-discharge batteries are at 20.4 V, so the board may drop no more than 0.4 V from battery to output terminals on a 2 A circuit while the total is 6 A.
- Load: strobes are switching converters charging a flash capacitor. Current is lumpy, peaking at about twice the average, and all of them recharge at the same moment after each flash. The 2 A and 6 A limits are peak figures.
- Short on one circuit, before or during alarm: that circuit shuts off and retries. The other three stay lit and in step.

**Patterns, set per circuit with switches.**

1. Steady with sync: a gap of about 20 ms once a second to keep strobes in step. Unsynchronised strobes in one room are a seizure risk. All four circuits gap together, within 1 ms. Gap timing adjustable in firmware, since appliance makes differ.
2. Temporal-three for horn-only circuits: three 0.5 s pulses, 0.5 s apart, then 1.5 s pause.
3. Follow the panel input.

**Trigger input.** One circuit from the existing panel, polarity-reversing, 8 to 33 V in alarm, 6 mA maximum draw. Isolated from everything else here. The panel's own end-of-line resistor moves to our terminals so the panel still supervises its wire. When the booster has a fault it opens that loop, so the old panel shows trouble. An alarm must still get through while the loop is open.

**Other signals.** General trouble relay, changeover contact, energised when healthy so a dead board reads as trouble. Separate mains-fail relay. Both 30 VDC, 1 A. LEDs for mains, battery, earth fault, and each circuit's alarm and trouble state. Reset and lamp-test button.

**Earth fault.** The 24 V system floats. Any field wire to building earth at 10 kohm or less, either polarity, lights the earth-fault LED and drops the trouble relay. One such fault must not stop an alarm. Whatever we add for sensing, surge protection or EMI also connects to earth; it must not look like a fault or mask one.

**Where the difficulty is.**

- The same two terminals measure a couple of milliamps for years, then switch amps. Protection and switch leakage in standby is part of the resistor reading. No reset or power-up order may put forward voltage on a line by accident.
- Long wires in an old building bring in lightning surge and lift-motor noise. Cable inductance kicks back at each sync gap and each short.
- Heat. The cabinet is sealed, 0 to 49 °C, and in alarm the supply delivers 6 A from a rectifier with large ripple while the output stage must stay low-loss.

**Firmware failure.** Microcontroller family is open. If it hangs or loses its program, a panel alarm must still put steady 24 V on all four circuits. Unsynchronised is acceptable then; silent is not.

**Mechanical.** Up to 230 x 150 mm, mounts on standoffs. Field terminals along the bottom edge for 12 to 18 AWG, pluggable or screw. Battery and transformer connections at one side, away from field wiring. Every terminal labelled.

**Open.** Regulator arrangement, how the battery joins the bus, reversing switch type, supervision and earth-fault method, layer count.

**Out of scope.** Voice, network connection, brand-specific horn-silence codes, auxiliary power output, loop-return (class A) wiring.
