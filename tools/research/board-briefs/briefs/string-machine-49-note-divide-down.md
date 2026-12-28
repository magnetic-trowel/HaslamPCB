# String machine on one board: 49 notes, all at once

The sound of a mid-seventies string ensemble, on one new board, to go in a keyboard cabinet I'm building. The old machines are dear and half dead. I'm a joiner, so the woodwork is covered.

**What it should do.** Every one of the 49 keys sounds at the same time if I lean on it with both arms. No voice stealing. All notes come off one master clock divided down, the way the originals did it, so octaves are locked dead together. Two stops, each with its own level: normal pitch, and one octave up. That makes 61 tones, the lowest at 65 Hz and the highest about 2.1 kHz. Within 2 cents of proper tuning, please, with a knob to shift the lot by a semitone either way.

**Every note gets its own swell.** This is the part cheap copies skip. Press a second key while the first is held, and it fades in on its own. One attack knob (roughly 10 ms to 1 s) and one release knob (50 ms to 3 s) set all 49. Side by side, notes should match within 2 dB and swell at the same speed to the ear. The tone wants to be bright and buzzy like a bowed string, not hollow like a clarinet.

**Then the chorus.** Three analog delay lines side by side, each being swept slowly and quickly at once, mixed to left and right. I'll buy the delay chips myself and push them into sockets: the 8-pin 1024-stage kind, MN3207 or the V3207 copy. An off switch for the chorus.

**What I plug in**

- Keys: a 49-key bed with one contact per key and a shared common, on a ribbon about 300 mm long.
- MIDI in, on a 5-pin socket, playing the same 49 notes.
- Two line outputs, 6.3 mm jacks, about 1 V when I play a full chord. A two-handed chord mustn't turn to mush.
- Power from a 12 V DC wall adaptor, 1 A, the cheap switching sort. Expect muck on it.
- Knobs and switches wired to a header; I'll make the panel.

A small processor is fine for reading keys and MIDI, and it can work the gates. The sound itself has to stay analog from the dividers on: no samples, no digital delay.

**What went wrong last time.** I bought a kit with the same idea. With no keys down it whined like a hive of bees. Every tone runs all the time, and a little of each got past its closed gate and added up. I want all that together at least 60 dB under one held note. Don't cover it with a mute that opens when I touch a key, because then you hear the bees arrive with the first note. The kit's chorus whistled as well: its three delay clocks beat against each other as they swept past one another. I don't want to hear that at any setting.

**Fitting.** There's 400 mm by 180 mm behind the keys, 35 mm deep, lying flat, no fan. Keys ribbon along the front edge, sockets for the outside world along the back. Lay the notes out in order and label them, so when one dies in ten years I can find it. How the gates and dividers are made is your business, as long as nothing in there is already a museum piece.
