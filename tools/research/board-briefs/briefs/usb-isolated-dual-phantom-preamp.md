# Two-channel microphone preamp with real 48 V phantom, run from a phone charger

Two XLR microphone inputs, two balanced line outputs, and a USB-C socket used only for power. It serves podcasters and location recordists who plug whatever charger is in the bag into it, then feed a mixer or recorder that is earthed somewhere else.

Performance to aim for, per channel:

- gain adjustable from 10 to 60 dB
- equivalent input noise of -125 dBu or better, 20 Hz to 20 kHz, 150 ohm source, at full gain
- output to +18 dBu into 10 kohm, on 5 m of cable
- response flat within 0.5 dB from 20 Hz to 20 kHz

Phantom is standard P48 on each input, switched per channel, delivering the full 10 mA to both microphones at once. A shorted cable must be tolerated indefinitely, on both inputs together, without upsetting anything else. Microphones will be hot-plugged with phantom on. That throws the stored charge of 48 V coupling capacitors at an amplifier meant for millivolts, and it has to survive that for years without the protection adding noise or distortion.

Supply is 5 V from any USB-C source offering 1.5 A or more. No higher voltage may be needed. If the source offers less, show it on an LED and don't start the converters.

There are two traps. Cheap chargers put mains-derived hum and switching noise on their ground, and the mixer completes the loop, so the audio side must be galvanically isolated from USB. A barrier with a lot of capacitance across it only moves the problem up in frequency. The second is that the board makes about 3 W, including 48 V, a few centimetres from inputs where the noise floor is under half a microvolt. Converter products that beat together or fold into the audio band count as a failure even when the ripple looks small.

The box is metal, with inputs and gain knobs on the front, outputs and USB at the back. Converter topology, amplifier choice, output connectors and clip indication are left to you. No digital audio, no microcontroller unless you can justify it.
