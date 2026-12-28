# micro:bit robot board that survives flat batteries

Nearly every support email about our wheeled robot kit for primary schools is the same: "it resets when it hits the wall". The batteries are tired, both wheels jam, the voltage drops and the micro:bit restarts. We want a new board where that can't happen.

The micro:bit (V1 or V2) plugs into an edge connector and stands upright. The board drives:

- two 3-6 V brushed toy motors, forward and reverse with speed control, about 300 mA running and 1 A each when stalled
- two micro servos on the usual three-pin headers, up to about 700 mA each if forced against a stop

A V1 can only make three PWM signals at once, so there one servo is enough.

Everything runs from four AA cells, alkaline or rechargeable, so 6.4 V fresh and as little as 3.6 V under load near the end. The micro:bit takes its power from our board and is damaged above 3.6 V, so the cells can't feed it directly. We want it held between 3.0 and 3.5 V, with 100 mA to spare for a plug-in sensor, right down to that 3.6 V.

Both wheels jammed and both servos straining is about 3.4 A, and worn cells cannot deliver that without collapsing. Then the motors should give way, never the micro:bit. How is up to you, but don't rely on the pupil's program.

Children will put the cells in backwards, short a motor lead, and leave a wheel jammed for minutes. None of that may break anything or make a part too hot to touch. The USB cable is often plugged in while the batteries are on, and neither supply should push current into the other. Motors must stay still while the micro:bit is restarting or missing.

Pupils' programs still use the LED display and both buttons, so keep off the pins those need, and leave at least one of the big 0, 1, 2 rings free with a place to clip on.

The board is the robot's chassis plate, about 80 x 60 mm, with the battery holder underneath, so nothing but trimmed solder joints there. An on/off switch and a power light, please. Two layers, and cheap: we build 2,000 at a time.
