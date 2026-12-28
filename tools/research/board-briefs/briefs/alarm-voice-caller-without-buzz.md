# Alarm voice caller that doesn't buzz

Every time the modem in our alarm voice caller transmits, the customer hears it: brrp-brrp-brrp out of the speaker. Modem, processor and loudspeaker amplifier share one 12 V feed. A transmitting phone held against the board is much quieter, so most of it travels along the supply, not through the air. The last lab scan of that cable showed 90 dBµV at 150 kHz, with no input filter fitted. I want one new board instead.

When a panel relay closes any of four inputs, it plays a stored spoken message on the loudspeaker and to the keyholder it rings. During the call, the keyholder's voice comes out of the same speaker, so the amplifier is wide open while the modem is transmitting. There is no microphone on site. It collects new messages over mobile data.

**Feed.** 10.5 to 14.4 V from the panel's battery-backed supply, through up to 20 m of 0.5 mm² alarm cable, about 1.4 ohm there and back.

**Modem.** An LTE Cat 1 type with voice, in stock, for European bands. Most of my sites still fall back to 2G when LTE is poor, and that's the bad case: 2 A gulps from a rail of about 3.8 V, 217 times a second. Check that the exact version you pick handles call audio, because some in a family don't. SMA for the aerial, SIM reachable with the lid off.

**Speaker.** 8 ohm, 5 W at 12 V, on up to 10 m of plain two-core.

My test: volume at full, modem on 2G at maximum power, nobody talking: a metre away in a quiet hallway, I hear nothing. Call it 4 mV RMS across the speaker in the audio band. The whole unit, cables on, must also meet Class B conducted and radiated emission limits, with some margin.

I've seen people cure one of those and make the other worse, so treat the converter, filter, modem and amplifier as one job.

Terminals for feed, inputs and speaker go along the bottom, aerial at the top. It's a plastic wall box indoors, 0 to 45 °C. Processor, audio path and power scheme are up to you. Sirens and backup battery stay in the panel.
