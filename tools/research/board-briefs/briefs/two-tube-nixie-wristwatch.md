# Wristwatch with two IN-16 nixie tubes

This is the one circuit board inside a small run of nixie watches. I machine the cases myself.

Two IN-16 tubes lie flat, side by side, over the board. Raise your wrist and they show the hour for two seconds, then the minutes for two seconds, then go dark. The leads are soldered straight into the board. Each tube wants a supply of about 170 to 190 V and 2 to 2.5 mA through whichever digit is lit.

Everything runs from one small lithium polymer cell of about 150 mAh, sitting under the board. With both tubes lit that is over a watt, so more than 300 mA out of a very small battery, and the watch must not reset when that hits a half-empty cell. I want a week between charges at 40 looks a day. The rest of the time it only keeps time and waits for the wrist, and should take under 20 microamps doing it. A minute a month out is acceptable.

Charging is from a 5 V cradle through two contacts on the case back. They sit against sweaty skin, so they must be dead when the watch is worn, and the cradle will sometimes be put on backwards. Two small side buttons set the time. No Bluetooth, no app.

The board can be 45 x 32 mm at most, with parts no taller than 4 mm on either side. Buttons go on one long edge. The tube leads come in at a short edge.

Three things I care about beyond that:

- The case is bare metal and touches the wearer. High voltage must have no path to it, even with some damp inside, and when the tubes go out it should drop below 30 V within a second. Whatever does that can't flatten the battery meanwhile.
- No whine. I have heard others sing.
- The wrist sensor sits a few millimetres from the high-voltage supply. It mustn't see that as movement and keep the tubes alight.

How you make the high voltage and switch the digits is your business. I need to load the program with the board out of the case.
