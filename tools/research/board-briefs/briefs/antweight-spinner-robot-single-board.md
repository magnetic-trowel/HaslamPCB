# One board to run a 150 g arena robot

150 g arena robots all die the same way: three little boards, a nest of wires, and something shears off on the second hit. I want one board.

It takes a 2S or 3S LiPo (6 to 12.6 V) and runs two brushed drive motors, 0.3 A rolling and 1.5 A stalled, both directions. It also runs one sensorless brushless spinner motor: 5 A steady, 15 A for about a second while it spins up. The radio link is ExpressLRS on 2.4 GHz, received on the board.

Event rules say that losing the transmitter must stop everything. I want drive cut within a second and the disc stopped within five, even if the motor firmware has hung. The spinning disc holds about 3.5 J, so work out where that goes when it brakes, or when somebody pulls the battery link at full speed. On the last robot it went into the supply rail and took the radio with it.

The radio has to keep hearing the transmitter across a 10 m arena with the spinner at full current a couple of centimetres away.

Maximum 32 x 24 mm and 6 g without wires. Motor and battery wires solder on. Tall or heavy parts come off in hits, so avoid them. I need some way to update firmware, and one status LED.
