# Crank dip filler for a dashcam or CB radio

My dashcam reboots every time I start the van, and on a cold morning so does the CB. Everything I can buy to stop that is a full converter that runs all day. I'd like something lazier: an in-line lump in the 12 V lead that does nothing at all until the starter motor pulls the battery down.

**Most of the time** the output is simply the battery, less 0.15 V at most with 2 A flowing. No converter switching in this state, please. The CB listens at 27 MHz and shares both the lead and the ground. The camera has a parking mode, so the lead is live day and night; the box itself may take 100 µA.

**During a crank** the battery can fall from 12 V to 5 V in about 5 ms, then wallow around 6 to 8 V for as long as ten seconds. The output must not go below 9 V at any moment, including the changeover, with a 2 A load. At 5 V in, that is roughly 4 A from the battery. A really cold start may touch 3 V for some tens of milliseconds. The output may sag then, but the box has to recover by itself.

Going back is a changeover too. I don't want it chattering between the two states while the engine is catching and the battery bounces about. And while it is holding the output up, none of that energy should leak backwards into the sagging battery lead.

Usual vehicle abuse applies: battery connected backwards, 26 V from a jump start, 35 V clamped load dump for 400 ms, and the fast spikes. My camera and radio already live with the positive ones, so passing those through is fine. The box just has to survive. The lead has a 5 A fuse, and a shorted output should blow that and nothing else.

Two wires in, two out, soldered or screwed, all inside heatshrink or a small potted case behind the dash, up to 70 °C. Narrow is better than short; 25 mm wide would be lovely. How it senses the dip and what switches over are yours to choose. I'd rather not have firmware in it.
