# Scoring board for a two-player buzz-wire race

Each summer our school fair has a steady-hand game: two bent copper wires, each about 3 m long, and two players racing a metal loop along them without touching. Last year's version was a bell and an argument. This year I want a board that referees.

Each player has a hand loop on a 2 m flexible lead, the bent wire, and a metal rest at each end. Lifting the loop off the first rest starts that player's clock, and touching the far rest stops it. Touching the wire costs one of three lives and sounds the buzzer, after which further touches are ignored for a second so that a wobble isn't three lives. First home with a life left wins.

Pupils insist the machine cheats, so it has to be fair both ways. A brush as short as 50 µs must count. The other player's touch, the buzzer or a lamp switching must not. That is harder than it sounds: the bent wire is a 3 m aerial, and children in nylon jackets will discharge themselves into it all afternoon. A spark may at worst cost a life; it must not reset the game or damage anything. Anything a child can touch should carry no more than 5 V and a few milliamps.

What it drives, all 12 V and off the board:

- one electromechanical buzzer, 400 mA, on 1 m of wire
- six life lamps, three per player, 60 mA each
- a winner's lamp for each player, 250 mA

It also needs a start button and a readout of both times to a tenth of a second, readable at arm's length by whoever runs the stall.

Power is a 12 V, 7 Ah sealed lead-acid battery with crocodile clips, for a six-hour day. Somebody will clip it on backwards, and the battery can melt a wire, so plan for both. A low-battery warning would save me a trip to the car park.

I'd like the older pupils to change the rules, so use a microcontroller that can be programmed over USB from the Arduino software. Screw terminals for all the field wiring, please, clearly labelled. The rest is up to you.
