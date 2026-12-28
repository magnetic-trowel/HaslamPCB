# Eight-pad drum brain on a Pi Pico

My home-made practice kit needs a brain. I want a board the Pico plugs into, with eight jacks for drum pads and a ninth for the hi-hat pedal, all full-size 6.35 mm. One USB lead to the laptop carries MIDI and powers everything.

Each pad is a bare piezo disc on up to 3 m of cable. I put a scope on one. A ghost note gives about 30 mV, a proper whack about 10 V, and a rimshot can spike to 50 V, either polarity. Anything over 10 V can read as full volume, but between those two I want real dynamics, ghost notes included.

The snag is the Pico. It has only three free analogue inputs, they stop at 3.3 V, and its own notes admit to roughly 30 mV of offset. There goes my ghost note.

The peak of a hit lasts about a millisecond and two pads often land together, so every pad needs catching. From stick to MIDI message I'd like under 5 ms.

And no phantom notes from the board. A rimshot on the snare mustn't show up on the tom input next to it, and an empty jack should stay silent.

The pedal is just a 10k pot on a stereo jack.

Two layers, please, and nothing too tiny to rework. I'm writing the code, so just tell me which pin does what.
