# Pixel hourglass on a single board

For my design course I'm making a three-minute egg timer you turn over like a real hourglass, except the sand is light. Two 5 x 5 squares of LEDs stand on their corners, one above the other, and touch at the tips. Twenty lit grains trickle from the top one to the bottom one. Tilt it and they slide; flip it and it starts again.

Others use ready-made display modules in a printed case. I want the bare board to be the object: hourglass outline, matt black, only LEDs on the front and everything else behind. Each square is about 30 mm on a side, so the whole thing is around 90 mm tall.

The waist is the pretty part and the problem. I want it no wider than 10 mm, and whatever one half needs from the other has to cross there. It also gets picked up and flipped all day, so it mustn't crack at that point.

It runs from a flat 300 mAh lithium cell, the kind with its own protection board, stuck to the back. It should last an evening, about six hours. USB-C charges it, reachable while it stands either way up. No visible flicker, and every grain equally bright however many are lit in a row.

Laid flat it goes to sleep, and it should survive six months in a drawer. No radio and no buttons.
