# Stereo DAC HAT that owns the audio clock, isolated from the Raspberry Pi

This goes into streamers we install in listening rooms.

| | |
|---|---|
| Host | Raspberry Pi 4 or 5, 40-pin header, standard HAT outline and holes |
| Audio in | I2S, stereo, 44.1 to 192 kHz, up to 24 bits in 64 bit clocks per frame |
| Audio out | two RCA jacks on one edge, 2 V RMS full scale, into 10 kohm or more and 3 m of cable |
| Power | the Pi's 5 V pin, 300 mA maximum for the whole HAT; its 3.3 V pin for the EEPROM and Pi-side logic only |
| Identification | HAT EEPROM, so the driver loads at boot; one already in the Linux kernel is preferred |

The board has to be the clock master. Two low-jitter oscillators, 22.5792 and 24.576 MHz, live beside the converter, and the Pi runs as I2S slave. The Pi picks the oscillator when the sample rate changes. That change, power-up and a Pi crash must all be silent at the RCAs.

Everything from the oscillators to the jacks is galvanically isolated from the Pi, control lines included. This is for noise, not safety. Our installers currently cure hum and processor whine with an external USB isolator, and I want that box gone. An isolated supply that pushes switching current across the barrier would bring the problem straight back.

Targets at the jacks: 110 dB A-weighted signal to noise, THD+N of -95 dB at 1 kHz full scale.

At 192 kHz the bit clock is 12.288 MHz, so half a period is about 41 ns. The clock crosses the barrier to the Pi and the data crosses back; with ordinary isolators the worst-case round trip nearly uses that up before the Pi's own delay is counted. It must work on every unit, not just the bench sample. Nor may jitter picked up in crossing the barrier reach the converter.

The Pi sits in a metal case on metal standoffs, and the RCA shells must not find their way back to it through a screw or the panel.

Converter, output stage, isolators and regulators are your choice. No headphone output or volume control.
