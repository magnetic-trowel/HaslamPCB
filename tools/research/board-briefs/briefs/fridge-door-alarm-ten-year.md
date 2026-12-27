# Fridge door alarm that lasts ten years on one coin cell

A few times a year one of our fridges is left not quite shut on a Friday, and I bin the contents on Monday. There are about thirty of them, in the kitchens and staff rooms of a group of schools. I have tried two kinds of shop-bought alarm. Both had flat batteries within about a year, and nobody noticed until the next spoiled load.

What I want is a small round unit stuck to the inside edge of the door, with a magnet glued to the frame beside it. When the door has been away from the frame for about a minute it starts to beep, quietly at first and then louder in at least two further steps over the next few minutes. It stops the moment the door shuts. A delay of 45 to 90 seconds is fine. "Open" has to include ajar: a properly closed door leaves the magnet 5 to 8 mm from the housing and must never set it off, while a door held 10 mm further out by a milk bottle is the case that costs me money.

Our technology classes will build these, which fixes two things. There is to be no programmable part at all, because nobody here will maintain firmware and I want pupils to follow the whole circuit. And whatever is too small for a beginner's iron should arrive already fitted, leaving the battery holder, the sounder and a handful of larger parts for the class to solder.

It runs from a single CR2032, about 235 mAh when new, and I want ten years from it. That is 2.7 µA for everything before you allow for the cell's own ageing, so plan on less. Assume sixty door openings a day averaging 15 seconds, and an alarm of a minute or so each week. A door left ajar from Friday evening to Monday morning, 64 hours, should cost no more than about 5 % of the cell. The alarm may thin out to an occasional loud chirp after the first hour if that is what it takes.

At its loudest I would like 80 dB or better at 10 cm. That is the awkward moment electrically: the cell is at 3 °C, perhaps eight years old, and its internal resistance has climbed just as the sounder wants milliamps. If the supply sags enough to upset the timing or restart the sequence, the alarm will stutter or never reach full volume.

The other thing that will catch you out is water. Every time the door opens, kitchen air condenses on the unit. If the minute is timed with tens of nanoamps, a damp fingerprint or flux residue across the board carries about as much current as the timing part, and the delay drifts or never ends. We can brush on lacquer after assembly, but don't let correct operation depend on teenagers doing a perfect job.

The housing is a printed puck with room for a round board of 40 mm at most and 12 mm of height including the cell and sounder. It is stuck down with tape, so the cell must come out from the front, under a screwed cover because small children use some of these rooms.

How you sense the magnet, make the delay and drive the sounder is up to you. No lights, radio or temperature sensing. Two layers, and cheap enough to make forty.
