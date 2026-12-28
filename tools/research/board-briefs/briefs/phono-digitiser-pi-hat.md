# Turntable input HAT for a Raspberry Pi

This is for people with a few crates of records and one evening per crate. The turntable plugs into a Raspberry Pi 4 or 5, the Pi records, and the files leave over Wi-Fi. No separate preamp, no USB box.

**Signal.** Two RCA sockets and a ground post for the tonearm wire, all on one edge. Moving-magnet cartridges only: 3 to 6 mV at 1 kHz, into 47 kΩ. The turntable's cable already adds 100 to 150 pF; let the user add another 100 pF by jumper. The RIAA playback curve is applied on the board, within 0.5 dB from 20 Hz to 20 kHz, channels matched to 0.3 dB. Output is stereo I2S, 24 bits at 96 kHz.

**Level.** Loud cuts and scratches go far above the nominal level, so 50 mV at 1 kHz should still fit under full scale. No gain control. A red light per channel shows real clipping and stays on long enough to be noticed from the sofa. Record warps, at a few hertz, should not eat the headroom.

**Noise.** With the inputs terminated in 1 kΩ, hum and noise 70 dB below a 5 mV, 1 kHz signal, 20 Hz to 20 kHz, unweighted, while the Pi is recording and sending files. The input stage sits about 16 mm above a computer with switching regulators and a Wi-Fi radio, and the RIAA curve gives 20 Hz almost 40 dB more gain than 20 kHz. Whatever current the Pi's ground carries will be heard if the cartridge return shares it. The only power is the header's 5 V, which moves with processor load.

**Host.** Build it to the HAT+ specification: ID EEPROM on its two reserved pins and nothing else there, no harm done when 5 V is present and 3.3 V is off, 16 mm spacers. The header has no dedicated audio master clock, so decide where the converter's clock comes from and which side leads the I2S bus. An existing Linux driver for the converter matters more to us than the last decibel. Nothing stacks on top.

Converter, amplifier and supply arrangement are yours. Two layers preferred; explain it if you need four.
