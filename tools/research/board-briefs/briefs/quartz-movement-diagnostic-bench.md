# Diagnostic instrument for quartz watch movements

Three faults account for nearly all of the several hundred faulty quartz watches our conservation workshop sees each year: a damaged motor coil, a gear train stiff with old oil, or a failing circuit. We would like one bench instrument that tells them apart in under five minutes without further dismantling.

The movement, out of its case and with its cell removed, rests in a plastic holder on top of the instrument. Two fine spring probes on a 20 cm lead touch its battery contacts. The instrument replaces the cell and makes four measurements.

**Consumption.** A healthy movement averages about 1 µA at 1.55 V, and makers' limits are typically 1.3 µA. That average is made of a tiny resting current plus a motor pulse, once a second or less often, lasting a few milliseconds, often chopped, and peaking at 1 to 2 mA. We need the average to 2 % or 20 nA, whichever is larger, and separately the resting current between pulses and the shape of the pulse at a resolution of about 50 µs. The supply must not sag by more than 10 mV during the pulse, or we are measuring our instrument instead of the watch. A resistor large enough to show nanoamps drops far too much at a milliamp.

**Lowest running voltage.** The simulated cell should be adjustable from 0.8 to 3.3 V, accurate to 10 mV, and able to step down slowly until the motor stops. A clean movement keeps going below about 1.3 V; one with friction does not. A probe slipping across the circuit must not damage it, so the available current should be limited to a few milliamps.

**Coil resistance.** Usually 0.8 to 2 kΩ, to 2 %, measured with a second pair of probes and the supply off. The movement makers warn against test voltages above 0.30 V and recommend 0.20 V. That limit applies to the open probes as well.

**Rate.** We want gain or loss to 1 second per month, which is 0.39 parts per million, from a 60 second measurement. Modern circuits correct their rate by dropping crystal cycles as rarely as once a minute, hence the long gate. The motor pulses should be sensed magnetically through the holder, so that a complete watch can be tested too. Pulse timing has to repeat to roughly 10 µs. The reference inside must hold its share of that error over 18 to 28 °C for three months between calibrations; we would calibrate from a GPS receiver's one-pulse-per-second output, 3.3 V logic.

Everything runs from USB-C at 5 V, under 300 mA, from a wall adapter or from a laptop that also logs the results. A small display module and three buttons on the board let it work alone.

What concerns me most is that these functions share one small box. The magnetic pickup will sit above a supply converter, a processor and a display that all switch current. The probe input, meanwhile, has to stay honest at a few nanoamps, and a fingerprint on a circuit board can leak more than that. Mains hum on the bench is a certainty, and winter static is likely.

The holder is centred over the board and is 45 mm across; the probe sockets should be on one side and USB on the opposite one. The measuring principle, converter and processor are for you to decide. We do not need battery testing or acoustic pickup.
