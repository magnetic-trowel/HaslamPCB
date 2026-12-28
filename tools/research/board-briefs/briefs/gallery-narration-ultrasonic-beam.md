# Ultrasonic beam speaker driver for one painting

Stand in front of one painting and you hear its narration; at the next you hear almost nothing. That is the exhibit we, a student team, owe a city museum in six weeks, with money for one run of five boards. Audio rides on a 40 kHz carrier, and the air turns the beam back into speech.

The load is a ceiling panel of fifty Pro-Wave 400ST160 transducers, all in parallel on 1.5 m of cable. Together they look like 120 nF, ±20 %, except near 40 kHz, where the impedance dips to roughly 13 ohms and then climbs again.

The carrier needs just 1 to 2 V rms. But the transducers are sharply tuned: 3 kHz either side they are about 14 dB weaker, so the speech sidebands have to be boosted. We therefore want clean peaks of 14 V across the panel, response within 3 dB from 37 to 43 kHz with the real panel connected, and distortion under 1 %. The amplifier type is yours, but whatever you pick must stay stable into that odd load, cable included.

Audio comes from a media player on a 3.5 mm jack, up to 2 V rms. A processor of your choice filters it to 300-3000 Hz, corrects for the distortion air adds, and modulates. We'll write that code, loaded over USB. Silence should mean no carrier.

Safety is what the museum asks about, because nobody can hear when this is too loud. Their limit is 115 dB of ultrasound at the nearest ear, 2 m away, and this panel could pass that easily. So average drive needs a ceiling set by a screwdriver adjustment that firmware cannot exceed. We accept that this means soft speech in a quiet room. A normally-closed contact from their proximity sensor, on 10 m of wire, must silence the output within 100 ms if it opens or the cable is cut, even with the processor hung.

Power is a 24 V, 2.5 A adapter. The box is closed, fanless plastic above the ceiling, 35 °C, running ten hours a day. The panel cable is unshielded and the museum has radio microphones, so keep any switching edges off it.
