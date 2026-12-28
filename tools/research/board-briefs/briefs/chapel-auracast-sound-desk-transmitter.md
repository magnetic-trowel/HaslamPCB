# Auracast transmitter to replace our dead hearing loop

The loop amplifier in our chapel died last winter and the maker has stopped supporting it. Half the loop wire is under a new floor, so I am not repairing it. I want to broadcast the sound desk to people's hearing aids and earbuds with Auracast instead. I have built a few boards and can solder, but I'd like this one designed properly because it will sit on a shelf in the vestry for ten years with nobody looking at it.

What goes in:

- Two balanced inputs on XLR sockets. Each has a switch for line (up to +20 dBu from the desk) or microphone (a dynamic mic, peaks around -45 dBu). No phantom power.
- One tap from the 100 V loudspeaker line on a two-pole screw terminal. The village hall next door has no desk at all, only an old public-address amplifier, and I'd like to build a second unit for them. The tap should take less than 0.2 W from the line.

A front switch picks the source: the XLR pair as stereo, the pair mixed to mono, or the speaker line. Each XLR input has its own level knob, and a short row of LEDs shows level. The desk is run by volunteers, so assume somebody will send it far too much. It should limit cleanly in that case and must not be damaged by it.

What goes out is an LE Audio broadcast. Nordic's nRF5340 is my choice, since its audio software already does this, and a ready-certified module built around it is welcome. I need the 24 kHz sample rate that hearing aids must support, and 48 kHz for earbuds, mono or stereo. People will hear the room and the broadcast together, so the electronics should not add more than a couple of milliseconds beyond what the radio format needs.

The vestry has a thick stone wall, so the antenna goes in the chapel on 3 m of thin coax from an antenna connector on the back panel. That cable loses around 4 dB, and here I'm allowed 10 dBm radiated. The chip's own few milliwatts won't reach that, so there has to be a power amplifier, with its output adjustable in software. Please leave enough in hand for a longer cable. The chapel is 25 m long and a hundred people soak up a lot of signal.

Power is normally PoE (802.3af) from the switch in the vestry, and the same cable carries a small web page for the broadcast name, password, levels and status. The hall has no such switch, so it also needs a 12 V DC jack for a plug-in supply. Either one alone must run it, and having both connected must do no harm. I expect the whole thing to use under 4 W.

My real worry is noise. The old loop hummed, and I spent years chasing it. The desk is earthed at one end of the building, the loudspeaker amplifier at the other, the network cable comes from somewhere else again, and the 12 V supply could be anything. Plugging in any combination of those should not produce hum. On top of that, the radio amplifier draws its current in bursts timed to the audio frames, 100 a second, which lands right in the audible band, and the PoE converter is in the same box. On the line inputs I want everything unwanted, hum, buzz and hiss together, 80 dB below full level with the radio running at full power and the box on PoE. For the microphone setting 65 dB below a -45 dBu peak will do. Response should be flat within 3 dB from 50 Hz up to 11 kHz, or to 20 kHz in the 48 kHz mode.

The 100 V line needs some respect too. It is 141 V at the peaks, one side may be earthed at the amplifier, and it runs through the roof, where it picks up whatever a nearby lightning strike leaves behind. It must be safely separated from anything a volunteer can touch, including the XLR shells and the network socket.

The box is a half-width 1U metal rack case, so the board can be up to 200 x 150 mm and nothing on it taller than about 35 mm. Knobs, source switch and level LEDs are at the front. XLRs, speaker-line terminal, network, 12 V and antenna are at the rear, and I'd like the antenna connector kept away from the XLRs. No fan. The vestry goes from 0 to 35 °C and gets damp.

I also need a debug connector for loading firmware, and a recessed button to restore the settings when somebody forgets the password. How you isolate the inputs, which converter you use and how the supplies are arranged are up to you. Leave out Dante, recording, battery backup and a headphone output. If one transmitter turns out not to be enough I will add another box later.
