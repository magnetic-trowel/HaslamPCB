# Two-channel FM passive radar receiver with Gigabit Ethernet

Our radar course has no transmitter, so local FM stations do the illuminating: one antenna listens to the station directly, a second looks at the sky, and correlating the two reveals aircraft tens of kilometres away. Dongle receivers get the idea across but overload near the city, so we want a proper one.

**Interfaces**

| Connection | Requirement |
|---|---|
| Antenna inputs, 2 | SMA, 50 ohm; switchable 5 V, 100 mA for a masthead preamp, off at power-up, short-proof |
| Reference input | SMA, 10 MHz, 0 to +10 dBm, optional |
| Time input | SMA, one pulse per second, 3.3 V logic, for time stamps |
| Data | RJ45, 1000BASE-T, UDP to a PC |
| Power | 12 V DC ±10 %, 15 W at most |
| Service | FPGA programming header, a few status LEDs |

**Limits that matter**

- Both channels digitise all of 88 to 108 MHz at once, simultaneously sampled from one clock, 14-bit converters. Sampling the band directly without a mixer is what we had in mind.
- At least 68 dBFS signal-to-noise with a full-scale tone at 100 MHz, clock jitter included.
- Noise figure below 8 dB at maximum gain. Gain steps over about 30 dB, set separately per channel, so -10 dBm of combined stations does not clip.
- Rejection of 60 dB wherever another band would fold onto ours, whatever sample rate you pick. Business radio, digital broadcast and shortwave are all strong here.
- Isolation between channels of 70 dB or better across the band, connector to digitised output.
- Spurs inside the band below -90 dBFS with the inputs terminated and Ethernet running flat out.

**Data rates**

The raw samples are well over what the network can carry, so the FPGA must reduce them. Normal use is up to ten selected stations, each as 250 kS/s complex, 16 bits per component, from both channels: about 160 Mbit/s. A second mode sends the whole band from both, 25 MS/s complex at 8 bits: 800 Mbit/s before packet overhead. We write the gateware. It needs roughly a mid-size Artix-7's worth of logic and multipliers, and no external memory beyond the configuration flash.

**What fools a radar**

An echo is found by integrating for a second, so it can lie far below the noise and a hundred decibels below the direct signal. Anything on the board that does the same trick becomes an aircraft. Hum is the nasty one: aircraft Doppler here is at most a couple of hundred hertz, so 50 or 100 Hz ripple that modulates an amplifier's gain appears as targets at a believable speed. The network side is no friendlier. The usual 25 MHz Ethernet crystal has its fourth harmonic at 100.0 MHz, mid-band.

**Mechanical**

It lives in a closed aluminium box that carries the heat away, no fan, 0 to 50 °C ambient. Radio connectors on one short end, network and power on the other. Up to 180 x 110 mm; shield cans are welcome.

Sample rate, clock source, filter design, supply scheme and FPGA are up to you, but stay with converters we can actually buy in small quantity. A common test signal that can be switched into both channels for matching would be useful, provided that it does not become a leak between them when off. The correlation runs on the PC and the antennas are ours.
