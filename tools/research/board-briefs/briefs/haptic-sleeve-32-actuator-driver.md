# Driver board for a 32-actuator haptic forearm sleeve

The sleeve presents sound as a moving pattern on the skin. Thirty-two coin-type linear resonant actuators sit around the forearm. A microphone picks up speech, a processor splits it into bands, and each band becomes a spot of vibration that travels. This board does all of it and is worn on the sleeve, for research sessions of about two hours.

**The load.** Each actuator is a two-wire voice coil on a spring: 1.8 V rms rated, 68 mA rms typical, 90 mA worst case, resonant near 235 Hz with a high Q. Individual units differ by several hertz, and a few hertz off resonance costs much of the output. They take around 50 ms to build up when driven at rated voltage and longer to die away, so patterns smear unless the drive can push hard at the start and actively brake at the end. The drive must be bipolar with no DC.

**What I need per channel.** Amplitude from zero to rated in at least 64 steps, a drive frequency settable from 150 to 300 Hz in steps of 1 Hz or finer, and a controllable phase. New amplitudes for all 32 channels go out together every 5 ms or faster. When channels share a frequency, their timing should agree within 50 µs: phase between neighbours is part of the study. The board also has to find each actuator's resonance, at least in a calibration pass when the sleeve is put on, and report one that is open or shorted.

**Power.** One separate lithium-ion cell of about 1000 mAh, charged over USB-C. The cable is never connected while the sleeve is worn. All 32 actuators at rated drive is roughly 4 W, or 1.4 A from a nearly empty cell once losses are counted, and coordinated starts with overdrive go well beyond that. Normal patterns average about a fifth of full drive. Cap the total so battery current stays below 1.5 A, by scaling the pattern rather than by dropping out, and make sure a burst at 3.3 V cell voltage cannot reset the processor. A firmware hang must not leave coils energised.

**Sound.** The microphone is on this board, a fingertip from 32 switching outputs and a supply being pulled at 200-odd hertz, right inside the speech band. With every channel running, electrical pickup should stay below the microphone's own noise floor. Mechanical pickup from the sleeve is real too; put the microphone where I can fit a soft mount or gasket. Sound to skin drive should take under 20 ms, not counting the actuator's own rise.

**Processing and data.** Enough compute for a 16-band filter bank at 16 kHz plus the waveform timing. USB carries firmware, calibration data and patterns prepared on a computer. No radio.

**Mechanics.** The housing takes a board of 90 x 45 mm at most, with parts no taller than 5 mm. The actuators arrive on four flexible tails of eight, two along each long edge, with both wires of every actuator brought out: 64 conductors in all. The tails get unplugged for washing the sleeve, so choose connectors that tolerate it. USB-C is on a short edge. The underside faces the arm through 2 mm of plastic and should not pass 40 °C in a 25 °C room.

The connector family, output stage, whether a boosted rail is worthwhile, and the processor are your decisions. The sleeve, tails and actuators exist already.
