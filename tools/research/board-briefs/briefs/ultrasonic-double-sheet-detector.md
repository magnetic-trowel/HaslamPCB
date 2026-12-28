# Ultrasonic double-sheet detector for a school print room folder

The old folding machine in our school print room can't tell when the feeder has picked up two sheets together, and we find out a few hundred newsletters later. The community press club uses it two evenings a week as well. I'd like a small board that listens through the paper and stops the feeder when a double comes through.

One ultrasonic transducer sits below the paper path and sends short bursts up through the sheet. A second one above picks up whatever leaks through. With one sheet a little sound survives. With two, the thin layer of air between them blocks nearly all the rest. I already have a matched pair of 300 kHz air transducers, bare ceramic types 20 mm across with two leads and a few hundred picofarads, which accept short bursts up to 100 V peak to peak. They will face each other about 45 mm apart, tilted by the bracket so echoes don't bounce between the paper and the faces.

The lower transducer mounts on the board itself, at one end. The upper one comes back on 40 cm of thin shielded cable. The board slides into a slot between two rollers, so it can be no wider than 35 mm and up to 130 mm long. Terminals go at the end away from the transducer.

We fold everything from 60 g/m² copier paper to 250 g/m² card. On the bench a full-voltage burst gave me about 50 mV at the receiver through clear air. By my reckoning 80 g paper takes that down by some 45 dB and the card by 55 dB, so a good single sheet of card is under 0.1 mV and a double of thin paper is a few microvolts. The board only has to be sure that a double is a double, but it must never call heavy card one.

One thing tripped me up on a breadboard. The drive burst jumps straight into the receiver wiring the moment it is sent, and it is far bigger than the sound. The sound needs about 130 µs to cross the gap, so the two can be told apart if the receiver has recovered by then.

The feeder runs up to five A4 sheets a second, with the paper moving at roughly 2 m/s. I want the output to change within 5 ms of a double arriving, based on more than one burst so a crease or a speck of dust doesn't stop the job.

Power is the machine's 24 V DC, anywhere from 18 to 30 V, and it also feeds a clutch solenoid that kicks the supply each time it releases. Keep the board under 100 mA, not counting the output. Outputs:

- "double", switching 24 V at up to 100 mA into either a controller input or a small relay coil, and surviving a short;
- "ready", same type, which drops out if the board or a transducer has failed.

Volunteers change paper stock often, so I'd like a teach button that learns the current sheet, remembered after power-off, and three clear lights for no paper, one sheet and two sheets. A scope point on the received burst would help me line up the bracket.

Microcontroller or plain analogue, how you make the drive voltage, and the receiver design are your choice. This protects print jobs, not fingers; the machine's own guards stay.
