# Cordless touch probe board for a small milling machine

The cable of my touch probe has snagged on the mill once too often. It's a small CNC machine in a one-man shop. I've turned up a new probe body and want a board to go in it: battery inside, no wire, and the machine stops when the ball touches the work.

The mechanical half is done. Three pins sit on six balls and make one closed circuit; any touch lifts a pin and opens it. That comes up to the board as two wires. Clean, it reads a few ohms. With a film of oil it can creep to a couple of hundred, and I'd like a warning before it gets bad enough to give false touches.

What I care about is that the delay is the same every time. I probe at up to 500 mm/min, and at that speed one millisecond is about 8 microns. A steady delay calibrates out; a wandering one is measuring error. Give me up to 10 ms from touch to the receiver's output changing, but no more than 0.1 ms of variation either way. That has to hold when a radio message gets lost and has to be sent again, and when a rattle opens the contacts for a few microseconds during a fast move. Those rattles must not stop the machine.

The receiver is a separate box by the controller, not part of this job. A friend is writing the code for both ends on a Nordic nRF52-series chip at 2.4 GHz, so use that family. The machine side treats silence as a touch: while probing, the probe says "still closed" at least every 10 ms, and if it goes quiet the machine stops. Range is 5 m at most, inside a sheet-metal enclosure, a hand's width from a spindle driven by an inverter. The spindle is stopped when probing, but the inverter stays live and everything in that body is bolted to it.

The body is aluminium, 40 mm outside, with a 12 mm tall plastic ring around it at board level. That ring is the only way out for the radio, and also the window for the lights: green for ready, red for touched, visible from any side. The board is round, 34 mm across at most, held by three M2 screws. There's 11 mm of height above it for the battery and 3 mm below it for parts. A 24 mm coin cell (CR2450) suits me because I can buy it anywhere. It covers most of the board and it's a big lump of metal, so think about where the antenna goes. It also sags if you pull hard on it, more so when it's old or the shop is at 5 °C.

It lives in the tool rack most of the day and should wake when I pick it up, then drop back to sleep after a couple of minutes of no use. No switch. I'd want a year from a cell at about 20 minutes of probing a day, so call it 2 mA average awake with the lights included, and 5 microamps asleep. Send the battery level along with the rest.

Shop air is misty with coolant and I'll coat the board. Leave me some pads I can reach for loading the code with the body open. How you sense the contacts, wake it up and radiate through that ring is up to you.
