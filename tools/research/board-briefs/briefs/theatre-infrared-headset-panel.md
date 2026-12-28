# Two-channel infrared transmitter panel for theatre hearing headsets

One wall panel for a 120-seat playhouse, sending show audio to infrared headsets the theatre already owns. The show next door rules out FM radio: both houses would hear each other. Infrared stops at the wall.

**Interfaces**

| What | Limits |
|---|---|
| Audio in, two channels | Balanced line on XLR, +4 dBu nominal, +20 dBu maximum, up to 40 m from the mixer |
| Channel 1 | Programme mix, 2.3 MHz carrier |
| Channel 2 | Audio description, 2.8 MHz carrier |
| Modulation | Wideband FM, ±50 kHz peak, 50 µs pre-emphasis |
| Power in | 24 V DC, 1.25 A adapter, on up to 15 m of cable |
| Controls | Level trim and signal light per channel, one switch to turn channel 2 off |

Those carriers, deviation and pre-emphasis are what the headsets expect, so they're fixed. The centre frequencies must stay within 10 kHz over temperature.

**Light output.** The room is 12 x 14 m. The panel hangs beside the stage at about 4 m and has to cover every seat, including the front corners, so the beam needs to be roughly 120 degrees wide. The commercial unit I'm replacing put out 3.5 W of infrared in total and was just enough for two channels here. I want the same average optical power, at 850 to 950 nm, spread over many small LEDs so no single one is an eye hazard. Losing one LED shouldn't noticeably dim the room.

**Sound.** 50 Hz to 12 kHz, 60 dB signal-to-noise and under 1 % distortion at a headset with good reception. Peaks from an excited sound operator should be limited, not allowed to over-deviate. With no audio on a channel for 15 minutes its carrier shuts down, and it comes back within a second. The headsets hiss if the carrier flickers, so make that transition clean.

**Where these go wrong**

- The LEDs have to follow a megahertz carrier. Ordinary remote-control types are too slow, and the current for a whole panel of them is over an amp in total at these frequencies.
- That current is spread across a board bigger than a hardback book. If it goes round large areas it becomes an AM transmitter, which is the very thing we're avoiding. The supply and audio cables make good aerials for it too.
- If both carriers share an LED driver that isn't linear, they mix. One of the products lands on 3.3 MHz, which is another standard headset channel.
- The same carriers must not creep back into the balanced inputs. The old panel buzzed whenever the mixer's cable was moved.

**Mechanical.** Closed plastic housing with a dark infrared window in front, 280 x 160 x 55 mm outside. An aluminium back plate is available for heat. Everything in total is up to 30 W in, silent, no fan, in a lighting-heated room at up to 40 °C. LEDs face forward from the board; connectors come out of the bottom edge.

I don't need a network port, a display or a radio of any kind. How you generate and modulate the carriers, whether analog or digital, is your decision, as is how LEDs are grouped and driven, and whether each channel gets its own. Please provide a way to check carrier frequency and LED current on the bench without a headset.
