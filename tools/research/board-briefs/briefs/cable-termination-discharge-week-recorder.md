# Week-long partial discharge recorder for 12/20 kV cable ends

Failing insulation in a cable termination produces tiny discharges for months before it breaks down. We want to leave a box at a live termination for a week and learn whether that is happening, on which phase, and where in the mains cycle.

The sensors exist: clamp-on current transformers around the earth straps, 0.2 to 20 MHz, made for a 50 ohm load, each on up to 10 m of coax with a BNC. Three watch the phases; a fourth, on a nearby earth lead, recognises outside noise.

The hard part is telling pulses apart. A discharge gives between 1 and 140 mV with an RMS duration of roughly 7 to 15 ns. Inverters on the same earth give up to 600 mV and 40 to 160 ns. Only shape separates them reliably, so a 1 mV pulse and a 600 mV pulse must both be recorded faithfully at one gain setting. An input stage that clips, rings or recovers slowly invents discharges. We ask for four simultaneous channels, 14 bits at 100 MS/s, with total noise below 150 µV RMS in the sensor band.

That is 700 MB/s, so the board must find pulses itself. For each it keeps time, amplitude, width and mains phase. Expect 10,000 pulses per second per channel, some only 5 µs apart, and none may be lost while results are being stored. One-minute summary maps and a sample of raw waveforms go to a removable 32 GB card. A laptop collects them over 100 Mbit Ethernet.

Phase reference is a 9 V AC plug-in transformer, 50 or 60 Hz; one degree repeatability is enough.

Power is 24 V DC from the substation, 18 to 32 V, 12 W at most. The box is sealed and fanless, in a switch room that reaches 45 °C.

The straps also carry tens of amps at mains frequency, and thousands during a fault, when local earth jumps relative to everything else. Inputs should survive 1 kV, 1.2/50 µs surges through 42 ohms without the protection distorting small pulses. Supply, Ethernet and phase reference come from other earths, so each needs 1.5 kV isolation from the inputs.

All parts are your choice. We write the analysis software.
