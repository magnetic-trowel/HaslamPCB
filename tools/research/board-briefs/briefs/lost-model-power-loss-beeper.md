# Crash beeper that keeps chirping after the main pack is gone

Our flying club loses a couple of models a season in maize or long grass, and the receiver's own beeper is no help once the flight battery has been thrown clear. I'd like a small board that anyone can plug into a spare servo socket and forget.

It takes power and ground from an ordinary three-pin servo lead, about 150 mm long and soldered to the board. We leave the signal wire unused. In flight it tops up its own little cell. When the servo rail disappears for more than a few seconds it starts chirping, and it goes on for 48 hours. On the bench one press of a button shuts it up, and it stays quiet until the rail has come back and gone again.

The servo rail is not a nice supply. Most models run 5 V, some run 8.4 V, and a hard-working digital servo can pull it under 4 V for a moment and kick it several volts high straight afterwards. None of that may start the beeper or hurt it. Someone will plug it in backwards. Take no more than about 25 mA from the rail; some receiver regulators are feeble.

The cell is a single 40 mAh lithium polymer pouch, bought bare with no protection circuit. Count on 28 mAh of it by the time it is cold and two seasons old. Models hang in the shed all winter, silenced, so six months of that must not kill the cell.

For loudness I want 75 dB or better at 1 m, around 4 kHz, which should carry 30 m across a quiet field. That has to hold as the cell runs down. A chirp of 100 ms or so every ten seconds is enough to walk towards. A sounder small enough to fit is feeble straight off a lithium cell, and whatever you do about that must cost next to nothing between chirps.

30 x 15 mm at most, 5 g with the cell but without the lead. The cell sticks flat to the underside, so keep that side bare. It must chirp at -5 °C, though it needn't charge at that temperature.

Microcontroller or not is up to you. No radio, no GPS.
