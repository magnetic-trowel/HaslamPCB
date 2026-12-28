# Pink noise stick with an XLR plug

When a PA goes up I want steady pink noise at the end of any cable, without a laptop or a mixer that's already patched. The tool is a tube with a male XLR on one end.

The spectrum should follow true pink within 1 dB from 20 Hz to 20 kHz, then fall away steeply below about 10 Hz, since cone excursion down there does nothing useful. Balanced output, adjustable from microphone level (-50 dBu) to line level (+4 dBu), with noise peaks 12 dB above that left unclipped.

I'd like an analogue source, not a digital sequence that repeats. The usual choice is a junction in reverse breakdown, which wants roughly 9 V and returns some tens of millivolts, varying a lot between samples. The supply is two AA cells, so the converter making that voltage sits centimetres from the most sensitive node. No whistle or spur in the audio band may show on an analyser above the noise.

Twenty hours on alkalines, with level steady within 1 dB until it shuts itself off. No microcontroller needed.

The cells lie end to end behind the board, so the board can be long but only 22 mm wide. It must survive being plugged into live 48 V phantom power, on or off. Switching it on must not send a thump into a kilowatt of amplifier.
