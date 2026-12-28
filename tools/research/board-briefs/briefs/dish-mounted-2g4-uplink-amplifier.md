# 10 W, 2.4 GHz uplink amplifier that lives at the dish

Coax to the roof eats most of my 2.4 GHz power, so I want the amplifier out at the dish feed. It is for licensed amateur work, SSB and Morse through a geostationary satellite.

**The job**

- Input: 100 mW (20 dBm) peak from an exciter in the next box, SMA.
- Output: 10 W PEP into 50 ohm, SMA, 2400.0 to 2400.5 MHz.
- Linear: third-order products at least 25 dB below the two tones at full power. Harmonics 50 dB down.

**Power and control**

About 15 m of outdoor network cable brings nominal 48 V DC up from the shack. At the board, expect 36 to 57 V, with spikes when I plug it in live. I'd like the total under 50 W on a steady carrier. The board makes its own drain supply (28 V suits the transistors I know) and the gate bias. A spare pair carries RS-485: transmit on/off goes up; forward and reflected power, temperature and drain current come back. If the link goes quiet, it stops transmitting. When not transmitting, it should sit under 1 W.

**What worries me**

Heat first. Around 30 W comes out of a few square millimetres of transistor. It all has to reach the wall of a sealed die-cast box, and in summer sun that wall reaches 65 °C. Please show me the junction temperature sum.

Second, my last setup had an off-the-shelf 28 V converter, and its ripple appeared as faint copies of my signal either side of it. I want any such copies 60 dB down.

Third, water gets into the feed sooner or later. A bad match, or none, must not kill the output stage.

**Yours to choose**

The transistors, number of stages, board material and converter. Only pick RF parts that are still made; I can solder the output device myself if the assembler doesn't stock it. The exciter, box and receive side aren't part of this.
