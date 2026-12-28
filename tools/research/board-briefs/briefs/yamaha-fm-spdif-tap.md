# Digital recording tap for a Yamaha YM2151 and its DAC

To archive 1980s FM synthesiser chips I need the samples themselves, not what survives an ageing op-amp stage. The instrument is a small interposer: it plugs into the 16-pin DIP socket of the YM3012 stereo DAC, carries the original DAC on top, and emits 48 kHz, 24-bit S/PDIF. The DAC must keep playing.

It observes four 5 V lines: bit clock, serial data and two channel strobes. Each 16-bit word holds three unused bits, a 10-bit offset-binary mantissa sent low bit first, then a 3-bit exponent, to be expanded losslessly to linear PCM.

With the usual 3.58 MHz crystal the source runs at 55.93 kHz, but crystals differ between games. Any source from 45 to 65 kHz should convert without adjustment, with artefacts below -110 dBFS.

The synthesiser's drivers are weak and slow. Its clock output is specified for only 100 pF and may take 180 ns to rise, so the tap should add little load and must not double-clock on such an edge.

Outputs are an optical transmitter and a 75 ohm coax lead to a panel socket; the coax must not join the recorder's ground to the cabinet's. Power comes from the socket's 5 V pin, 4.75 to 5.25 V with visible logic noise, 200 mA at most.

Neighbouring chips limit it to 50 x 30 mm, nothing tall underneath. It must start unattended at every power-up.
