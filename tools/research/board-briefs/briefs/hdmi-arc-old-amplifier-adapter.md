# HDMI ARC adapter for amplifiers that predate HDMI

Purpose: let a television remote run a good stereo amplifier from before HDMI. The adapter connects to the TV's ARC socket and looks to the TV like an ordinary audio system. When the TV comes on, the amplifier comes on; when somebody presses volume, the volume changes. The owner should never have to touch it after installation.

Connections:

- HDMI type A receptacle, to the TV through up to 3 m of cable
- Stereo line output on two RCA jacks, 2 V RMS at full scale, level controlled by the remote
- Coaxial S/PDIF output on RCA, 75 ohm, for owners with their own DAC
- 12 V trigger on a 3.5 mm mono jack, 50 mA, surviving a shorted plug
- USB-C, power only, from an ordinary 5 V wall charger

Stereo PCM at 48 kHz is all we support. eARC, multichannel and Dolby are out. The adapter must tell the TV so during negotiation, and if a compressed stream arrives anyway it must mute: played as PCM, it is full-scale noise into somebody's speakers. No clicks or thumps at power-up, standby or cable removal.

Electrically, the adapter sits at the source end of the HDMI link although the sound travels towards it. It therefore owes the TV everything a real source provides for the handshake, and it has to find its own address before CEC will work. The ARC signal itself is only about 400 mV peak to peak, sharing a connector with 5 V logic.

The TV is usually double-insulated, so its chassis floats at a sizeable leakage voltage until something earths it. That something will be our connector, plugged in live. The same path can put hum on the line output, where we want noise and hum at least 95 dB below full scale with everything connected.

Total draw should stay under 500 mA. In standby it must keep listening for CEC on under 0.5 W. With its charger unplugged it must not hold down the CEC line, which other equipment shares, or be powered through the HDMI cable.

Controller, audio path and enclosure are open. Two layers if the hum and noise target survives it.
