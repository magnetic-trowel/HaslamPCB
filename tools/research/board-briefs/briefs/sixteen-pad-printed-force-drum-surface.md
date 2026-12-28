# Finger-drum surface with sixteen printed force pads

The main board in our hire company's dozen finger-drum controllers has three bad habits, and I want a replacement that doesn't share them. It misses ghost notes. A hard hit on one pad fires the pad beside it. And after a year of sweaty hands the contacts go dull and the pads stop matching each other.

The board is the sensor. The top face carries sixteen interdigitated contact areas in a 4 x 4 grid, each about 32 mm square on a 40 mm pitch. A single sheet of conductive film lies across all sixteen, and a one-piece silicone pad mat sits on that. Press a pad and the film's resistance across the contacts falls: over 1 Mohm untouched, somewhere between 30 and 100 kohm for the lightest tap I care about, and about 300 ohms for somebody really leaning on it. It is the same sheet everywhere, so every pad is electrically joined to its neighbours through the film, and mechanically joined through the rubber.

What a player should get:

- Note-on leaves the USB port within 4 ms of the finger making contact. The film itself takes 1 to 2 ms to respond and the computer only collects data once a millisecond, so there's little left for the electronics to waste.
- Velocity that is smooth from the lightest tap to a full thump. Current goes roughly with force, so a plain 12-bit reading of the whole range leaves about a dozen counts for a ghost note. That is what's wrong with the old one.
- The hardest hit on any pad causes no note from the other fifteen. Two pads struck within 5 ms of each other must both sound, even if one is loud and the other is a ghost note.
- Continuous pressure from every pad after the hit, with as many as ten fingers down at once.

I reckon each pad needs reading about 4000 times a second to catch the peak properly, which makes 64,000 readings a second overall. How you wire and scan the pads is up to you. The old board scans rows and columns, and with three pads held down it invents a fourth. I would also like you to think about the false hits that are real: a thump physically shakes the pad next door, and that arrives as a genuine small signal. One builder I know of put a piezo beside every force sensor to tell the two apart. If you can do it from the shape of the signal, better. If you think a second sensor is needed, say so, and it must live on the back.

Connections are along the rear edge: USB-C, a 3.5 mm TRS MIDI output, and a 6.35 mm jack for a footswitch. USB is the only power, and some of these get plugged into tired laptop hubs, so stay under 400 mA at 5 V with every pad squeezed. It must appear as an ordinary class-compliant USB MIDI device. The USB supply is filthy on some rigs and it mustn't turn up as chatter on a pad held at light pressure. Put four small buttons and four LEDs at the rear, outside the pad area, for choosing sensitivity and running a calibration. Calibration is stored on the board for each pad, because no two pads or sheets come out alike; part-to-part spread of 25 % is normal for this sort of film.

I maintain firmware for the RP2040 and would like to stay with it. I don't trust its internal converter for this job, but the choice is yours. I need to be able to reload firmware over USB without opening the case.

The case is the old one, so the board is 185 x 185 mm with the pad grid centred left to right and pushed towards the player, and there's 11 mm of clear space beneath, and 16 mm above the strip behind the pads. The board gets hit all night. It rests on a rigid frame round its rim and I can add supports beneath the gaps between pads, but not beneath the pads themselves, so tell me where you want them. Nothing on the top face within the grid may stand proud, not even a lump of solder, because the film rides on it and will read it as a finger. That puts nearly everything on the back.

Contact finish is where I want real thought. The film rubs against it, with sweat in the mix, and I want ten million hits a pad before it changes noticeably. If the usual thin gold won't last, tell me what will and what it adds to the price. Players come off dry carpets as well, and the static goes in at the gaps in the mat.

Stage temperatures run from 5 to 45 °C. The resting resistance wanders with heat and age, so a slow drift must not turn into notes. I'll cut the film, the mat and a rear panel to match your connectors. Four layers is fine.
