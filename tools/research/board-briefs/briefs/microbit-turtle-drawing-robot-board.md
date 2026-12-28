# Drawing robot board for the micro:bit

In my computing lessons, 11-year-olds program a small two-wheeled turtle that drags a felt pen over a sheet of paper. If a square closes, the maths was right. We've been doing this with jumper leads and little driver boards, and half of every lesson goes on loose wires. I'd like one board that the micro:bit pushes into and everything else plugs into, without tools.

What connects to it:

- A micro:bit, V1 or V2, in an edge socket, standing up so its display can be seen.
- Two 28BYJ-48 geared steppers, the 5 V kind with 50 ohm coils and a white five-way plug. Driven the usual way, with two coils on at a time, the pair takes about 0.4 A.
- A 9 g hobby servo that lifts the pen, on the standard three-pin lead. It takes about 0.2 A moving and 0.7 A if the pen jams.
- A holder with three AA cells, alkaline or rechargeable, on a lead.

**Power.** The cells give anything from 4.8 V fresh to 3.0 V tired, and the motors still need a steady 5 V or they start missing steps and the square doesn't close. The same cells should run the micro:bit through its edge connector, so no second battery pack. The pen only moves while the wheels are standing still, and the software releases the motor coils whenever they stop, so the two loads needn't be added up. A set of cells should last at least three 45-minute lessons.

My real trouble is resets. At the moment, when the cells are getting low, the pen servo kicks, the micro:bit restarts and the child loses the drawing. I want the micro:bit to be the last thing to give up. When the cells can no longer cope, the motors should stop, a light should say "new batteries", and the program should still be running.

**Children.** Assume every mistake will be made in the first week, and nothing on the board or the micro:bit may be damaged by it:

- one cell, or all of them, put in backwards
- the servo plug on the wrong way round
- the micro:bit pushed in facing the wrong way
- a motor or servo output shorted by a paper clip
- the USB lead plugged in for programming while the battery is on, or while it's off

A blown fuse that I have to replace counts as damage. Anything that recovers by itself, or after switching off and on, is fine.

**Software.** We use MakeCode. The micro:bit's display, both its buttons and its motion sensor must keep working, because the children use all of them. Once you leave those pins alone, along with the one reserved for accessibility, there are fewer left than two steppers and a servo seem to want. Please find a way round that which I can hide inside a couple of simple blocks, and which works on both versions. The motors must stay off while the micro:bit starts up or is being programmed.

An on/off switch that small fingers can work, please, and big clear labels beside every connector. The board is also the top deck of the robot, so have it assembled with nothing sharp on top. I need thirty, so ordinary parts and two layers. The chassis isn't cut yet, so I'll fit it around whatever size and mounting holes you choose.
