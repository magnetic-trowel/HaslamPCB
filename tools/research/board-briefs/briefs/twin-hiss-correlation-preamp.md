# Twin-channel preamp for measuring hiss below one amplifier's own noise

The quietest op-amps and voltage regulators I compare now sit below the noise of my instruments. This board puts two separate amplifiers on one input. Each output goes to one channel of an FFT analyser that averages the cross-spectrum: noise from the device under test is in both channels and stays, while each amplifier's own noise is in one only and averages away. After 10,000 averages an amplifier floor of 1 nV/√Hz should shrink to about 0.1. A 50 ohm resistor makes 0.9 nV/√Hz, so that is my everyday check.

**Input**

- One SMA, feeding both channels. Source resistance 0 to 100 ohm.
- AC coupled, because a regulator arrives with its DC on it: up to 15 V, either polarity.
- Plugging in a live 15 V source must not damage anything, on or off.
- High impedance in band. I add terminators outside.

**Each channel**

- Gain of 100 into a high-impedance load, 50 into 50 ohm, from a 50 ohm output. Matched between channels within 1 %.
- Useful from 10 Hz to 300 kHz, flat within 0.5 dB from 100 Hz to 100 kHz.
- Own voltage noise 1.2 nV/√Hz or less at 1 kHz.
- One SMA output.

**Both together**

- Input shorted, 10,000 averages: 0.15 nV/√Hz or less correlated residue from 1 kHz to 100 kHz.
- Current noise deserves the same care as voltage noise. Whatever either amplifier or its bias parts push back through the source appears in both channels, and averaging never removes it. With a 50 ohm source I want that contribution under 0.15 nV/√Hz.

**Protecting the analyser**

- Its inputs are rated for 200 mV DC at most. If an output goes beyond ±200 mV at the analyser, disconnect that output within 2 µs, hold it off long enough that repeated trips can't add up to a DC level, and reconnect by itself.
- The same applies at switch-on, switch-off, with one battery flat or missing, and while the input coupling settles after a 15 V step. One amplifier I tried let through a 4 V spike when its switch bounced.
- One LED per channel for "disconnected".
- In the signal path this protection must add no noise or distortion I could notice.

**Power**

- 9 V batteries only, on flying leads, separate sets for the two channels. Twelve hours from fresh alkalines, working down to 7 V each, with a low-battery sign per channel.
- One switch action for everything.

**The trap**

The channels must share the input and nothing else they can avoid. Anything else they have in common, slow warmth included, looks exactly like noise from the device I am testing. The two grounds do have to meet, at the input and again inside the analyser, so think about what flows round that loop. Hum is common to both channels too.

**Mechanical**

- Die-cast aluminium box, batteries beside the board. Board 100 x 80 mm at most, 20 mm tall.
- Input on one short end, both outputs on the opposite end.

The amplifier can be an op-amp, discrete transistors or several devices in parallel, provided the parts are in normal stock. No digitising, no USB, no microcontroller. Please send the noise budget with the design: voltage, current and resistor contributions for 0, 50 and 100 ohm sources.
