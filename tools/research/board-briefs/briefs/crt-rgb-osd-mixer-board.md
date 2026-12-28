# RGB input board for old TVs that keeps the on-screen menus

I've put RGB inputs into a few CRT televisions, always by hanging resistors in mid-air around the video processor, and it shows. One set buzzes, one is dim, and on a third the volume bar vanished for good. Could you help me do it properly, on a small reusable board?

The video processor has red, green and blue inputs plus a blanking input that tells it to show them. In these sets the menu chip already uses all four. I want my console to share them, so the menus still appear whether I'm watching the tuner or playing a game. Over a game, letters simply added to the picture are fine.

The console side is a SCART-style feed over 2 m of cable: RGB at 0.7 V peak into 75 ohms, and blanking below 0.4 V for off, 1 to 3 V for on. The menu chip gives three colours and its own blanking, all roughly 5 V logic. My four outputs go to the video processor, whose colour inputs want AC coupling. Sync and audio go elsewhere.

Every chassis differs. Some want 0.7 V colour, some nearer 0.5 V, and some won't switch until blanking reaches about 3 V. I'd like to set those with solder blobs or a swapped resistor, clearly labelled.

I think the dim picture came from the two blanking sources fighting. Neither should drag the other down, or push current into a console that's switched off. Menu blanking also switches mid-line, so if it's slow or leaks into the colours, the letters smear.

The buzz I understand least. The board sits on 10 cm wires beside a flyback transformer running at 15 kHz, with the three colours side by side all the way. Shorter wires and a separate ground for the RGB cable helped last time.

It has to fit 35 x 25 mm, because that's the gap beside the video chip. I solder by hand, so big, well-anchored pads for the flying leads, please. Passive would be lovely, but I can steal a few milliamps at 5 V from the set. The console gets hot-plugged.

I only do this on sets with an isolated chassis, and I know about discharging the tube.
