# Fibre vibration interrogator card: optical pulse out, echo in, phase over Ethernet

A spare fibre lies in the same trench as our buried pipeline, and we are trialling it as a line of vibration sensors, so that a digger or a slipping bank shows up as a location rather than a phone call. The laser, optical amplifier and photoreceivers are bought in. This card replaces the rack of lab instruments driving them, which I can't leave in a hut for six months.

It fires a light pulse down up to 10 km of fibre, listens to the faint scatter coming back, and reports optical phase against distance. Vibration shows as a change in phase between shots.

**Pulse side.** An 80 MHz burst, 50 to 200 ns long in fine steps, goes to an external RF amplifier and acousto-optic modulator. It leaves on an SMA at up to 0 dBm into 50 ohms, with a 5 V logic gate alongside to blank the amplifier. Any light let through between pulses scatters from the whole 10 km at once and buries the echo, so the burst has to be at least 70 dB down within 200 ns of its end.

**Echo side.** Two balanced photoreceivers, one per polarisation, each drive a 50 ohm SMA with an 80 MHz beat of 1 V peak to peak at most, fading to about 1 mV. With a 50 ns pulse the useful band is roughly 60 to 100 MHz. Similar systems sample at 250 MS/s; another rate is fine if that band survives without aliasing. Both channels must sample together.

**What comes out.** Gigabit Ethernet on RJ45. Shots repeat at up to 8 kHz at full range. I want 16-bit phase per receiver every 5 m at the full shot rate, or every 1 m averaged down to 2 kHz. I also want a quarter second of raw samples from both channels on demand, for when the trial misbehaves. A 1 pulse-per-second input from a GPS receiver (5 V logic, BNC) timestamps the shots.

Because phase is compared between shots, the 80 MHz, the pulse timing and the sampling must never slide against each other. My acceptance check is a loopback: feed the burst back through an attenuator at 100 mV peak to peak and see under 5 milliradians rms of shot-to-shot phase scatter.

The awkward part is that the card makes 80 MHz a few centimetres from an input listening for 80 MHz. That leakage is a steady false echo that bends the phase wherever the real one fades. Referred to the receiver inputs, I want it under 100 microvolts peak to peak while listening.

Power is the hut's 24 V battery and charger, 20 to 30 V, with spikes when the valve actuators run. Budget 20 W for the card. The cabinet is sealed, has no fan and reaches 50 °C inside, so heat must leave through the wall the card bolts to. RF connectors go on one end; power, network and GPS on the other.

If it loses power or the network it must restart unattended, and take firmware updates over Ethernet without bricking itself. If the clock loses lock or a receiver overloads, flag it in the data rather than send plausible nonsense.

The choice of FPGA, converter, memory and clock source is yours, as is whether the processing sits on a bought module. Size is open. The laser, optics, RF power amplifier and event-recognition software are outside this job.
