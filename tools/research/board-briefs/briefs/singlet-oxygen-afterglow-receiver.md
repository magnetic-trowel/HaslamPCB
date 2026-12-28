# Receiver for the 1270 nm afterglow of singlet oxygen

Some dyes, when lit, turn dissolved oxygen into its reactive "singlet" form, and the direct evidence is a very faint glow at 1270 nm that fades over microseconds after a laser flash. The photochemistry group next door makes such dyes and needs to know how much singlet oxygen each one yields and how long it survives. The usual detector is a cooled infrared photomultiplier, which costs more than our whole student project. We have one semester, money for two board spins, and a box of cheap telecom avalanche photodiodes.

**What it does.** The board fires a pulsed diode laser, waits for the flash to pass, records the decay, and repeats a thousand times a second. It adds the shots together on board and sends the averaged curve to a PC over USB. Ten seconds of averaging should give a curve we can fit.

The decays we care about are about 3.5 µs in water, 14 µs in ethanol and 60 µs in heavy water. So we want roughly 3 MHz of bandwidth, 10 MS/s or better, and a record of 300 µs after each flash plus a short baseline before it.

**The detector.** InGaAs avalanche diode, 200 µm across, in a three-pin TO-46 can with a separate case pin, LSIAPD-S200 or similar. We supply it. It breaks down somewhere between 30 and 40 V, a different value for each one, written on the packet. We run it 1 to 4 V below that. Its gain is about 10 at 4 V below breakdown and 30 at 1 V below, with 10 to 30 nA of dark current at the lower gain. Capacitance is a couple of picofarads.

That steep gain curve is a problem in itself. Every volt changes the gain by more than a third, and we have seen figures of 0.1 to 0.2 V per °C for how the breakdown point of such diodes moves. The lab drifts by several degrees in an afternoon. We need the gain steady within about 3 % over 18 to 30 °C, so the bias has to follow the diode's own temperature, with the breakdown voltage and its slope entered in firmware for each diode. No cooler, please.

**How small and how fast.** By our estimate the glow at the diode starts between 50 pW and 5 nW, which is roughly 0.4 to 40 nA at a gain of 10. We would like receiver noise low enough that the diode's own dark current still matters: about 1 pA/√Hz in total at the input. Averaging 10,000 shots then brings the noise down to a few picowatts. Interference in step with the laser will not average away at all.

**The parts that worry us**

- The flash. Even through the 1270 nm filter, leaked light may push 100 µA through the diode for the length of the laser pulse, 200 ns to 1 µs. The trace has to be back within 1 nA of baseline by 1 µs after the light stops, and whatever tail is left must repeat from shot to shot so a blank sample can be subtracted.
- The bias converter. A millivolt of ripple at 1 MHz, through the diode's couple of picofarads, is around 10 nA: larger than most of our signals. It has to be quiet for the whole record.
- The laser trigger and the USB link are fast digital signals on the same board as a nanoamp input.
- Us. Somebody will open the lid with the lights on. The diode must survive that, and also a wrong breakdown value typed in, without unlimited current.

**Connections**

| What | Detail |
|---|---|
| Laser trigger out | BNC, 5 V logic into 50 ohm, 200 ns to 1 µs wide |
| Sync in | BNC, TTL, for a lab laser that insists on being master at 10 to 20 Hz |
| Analog monitor | BNC, 50 ohm, to look at single shots on a scope |
| Interlock | two-wire contact; open means no trigger, regardless of firmware |
| PC | USB-C, data and all power, under 500 mA at 5 V |

With an outside laser the record must line up with its sync pulse to better than one sample, shot after shot, or the start of the curve smears.

**Mechanical.** The diode sits at one end of the board and looks straight out through a hole in an aluminium box, against a filter holder. All connectors go at the opposite end. Stay within 110 x 60 mm so it fits on a lens post. We need to swap diodes without wrecking the board, and we know a socket adds capacitance, so tell us what you decided.

The amplifier structure, the way it survives the flash, the converter, and the choice of ADC and processor are open. We would rather hand-solder only the diode and connectors, and four layers is within budget. The laser, its driver, the optics and the filter are not part of this board.
