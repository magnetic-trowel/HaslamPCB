# In-line amplifier that breaks the cable ground loop in milliohm measurements

Power-plane impedance is measured with two network analyser ports: one drives the plane, the other listens. Below about 1 MHz the current returning through the cable braids adds its own voltage, and a 1 milliohm plane reads as ten. The commercial cure costs about two thousand dollars. My loan unit went back, so I'd like to build my own.

It goes in line with the receive cable. SMA in, SMA out, 50 ohms at both, overall gain of one when terminated. It must amplify the voltage between the input's centre pin and its *own shell*, and ignore whatever voltage sits between that shell and the output ground, which on my bench can reach ±100 mV.

What I need:

- DC to at least 200 MHz at -3 dB, within 1 dB to 100 MHz, no peaking.
- Shell voltage rejected by 60 dB from DC to 100 kHz and 50 dB at 1 MHz. One adjustment at build time is fine.
- Input return loss better than 20 dB to 100 MHz.
- Input noise of 5 nV/√Hz or less above 10 kHz. With 0 dBm drive, 1 milliohm gives me only 9 µV.
- Clean handling of ±1 V at the input, because the plane is often live at up to 1 V. Output offset under 5 mV.
- No damage from 5 V DC left on the input by mistake. Whatever protects it can't spoil the match or the bandwidth.

Power is USB-C, 5 V only, from whatever charger is nearby, up to 200 mA. Any converter hash that gets through lands right in the band I sweep; I'd like nothing above 0.2 µV referred to the input. The charger may also be earthed, and that must not hand the loop a new way round.

The awkward part is that input shell. Tie it to the board's ground and the box does nothing. Leave it hanging and it stops being a 50 ohm input somewhere in the tens of megahertz. How you bridge that, and how the amplifier is built, is up to you.

It'll live in a small die-cast box, SMAs on opposite ends, with the input connector insulated from the metal.
