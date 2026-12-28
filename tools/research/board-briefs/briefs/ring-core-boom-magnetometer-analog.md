# Three-axis analog fluxgate electronics for a boom sensor

**Use.** Three hand-wound ring cores sit at the end of a 3 m boom, on a sounding rocket or an unattended field station. This board sits in the instrument box and turns them into three voltages that the customer's own recorder digitises. No processor, no programmable logic: the last customer had to requalify our firmware and does not want to again.

**Performance, per axis**
- ±65 µT gives ±10 V, DC to 100 Hz
- Electronics noise below 0.05 nT/√Hz at 1 Hz, about half of what the whole instrument is allowed
- From the electronics, over -30 to +60 °C: offset drift below 0.5 nT/°C and scale stable to 0.2 %

**Sensor.** The three drive windings are in series: about 2 Ω with the cable, and roughly 10 µH once saturated. Alternating pulses of about 1.5 A peak and a few microseconds, at 10 to 15 kHz, saturate them well. Each axis has a sense coil (about 1 mH, 10 Ω) whose field signal appears at twice the drive frequency, 5 µV per nT, and a 40 Ω feedback coil that makes 10 µT per mA. Keep the core near zero field with it. That coil is copper, so its resistance moves by about a third over our temperature range, and the scale must not follow.

**Supply.** 22 to 34 V, nominally 28 V, under 2.5 W in total, with reversed polarity survived. Supply return and recorder ground are joined elsewhere, so keep our current pulses out of the signal return.

**What decides success.** Amps of core drive and microvolts of signal share one board and one boom cable. Any lopsidedness in the drive looks exactly like magnetic field. On our last unit the power converter also beat with the drive and wandered through the 100 Hz band.

The recorder is 5 m of cable away. No two hand-wound sensors match, so we trim each board to its own on the bench, with every adjustment reachable from one side. It has to survive launch vibration, so nothing tall or unsupported. Size, connectors, how you drive the cores and how you detect the signal are your choice.
