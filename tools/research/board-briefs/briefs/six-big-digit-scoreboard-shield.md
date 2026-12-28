# Scoreboard shield for six big digits

The village pitch needs a new scoreboard and I've said I'll build it. Could you do me the shield that sits on the Arduino Uno R3 and drives the digits?

There are six seven-segment digits, about 130 mm tall, red, common anode: two for each team and two for minutes. Each segment is a string of LEDs that drops somewhere between 9.6 and 10.4 V at the 30 mA I want to run it at. There are no resistors inside, so something on your board has to set the current. I'm not using the decimal points.

My first try scanned the digits one after another. It looked weak in the sun and striped in everybody's phone videos. So this time every segment that's on stays on, all 42 of them if it says 88 88 88. That's about 1.3 A.

One brightness setting from the sketch covers the lot, from full in sunshine down to about 10% for evening training. If that is done by pulsing, make it fast enough that phones don't see it. At any setting the segments should look equally bright.

Power is a 12 V, 3 A supply brick, give or take 5%. It should feed the shield, and the Uno from there, so there's only one plug. Somebody will eventually wire it backwards.

The bit that worries me is heat. The volts left over between the 12 V and the LED strings turn into warmth on the board, a few watts with everything lit. The Uno is directly underneath, and the box stands in the sun with no fan, so call it 50 °C in there. The board can hang out past the Uno, up to 100 x 100 mm, if that helps spread it.

A few other things:

- One plug per digit, all the same, that can't go in the wrong way round. The cables are up to 1.5 m.
- Everything dark at switch-on until the sketch has sent a score.
- Leave me A0 to A5 and the serial pins for buttons and a radio module.
- I need to reach the Uno's USB socket with the shield fitted.
