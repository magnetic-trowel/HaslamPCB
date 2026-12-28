# Replacement controller for orphaned electronic sewing machines

Many sound domestic sewing machines are scrapped because the control board has died and the service manual's only advice is to fit a new one, which no longer exists. I want one board that replaces the original electronics in several makes. I will adapt the wiring and write the stitch firmware. The machines are used at home, by people with their fingers next to the needle.

**Power**
- 36 V, 3 A from an external isolated adapter. The mains side of the old machine is removed.
- Budget: main motor about 80 W at its heaviest, both steppers about 15 W, lamp 5 W.

**Main motor**
- Brushed DC, 36 V, 2.2 A in heavy cloth, winding about 1.2 ohm. It drives the needle shaft through an 8:1 belt.
- 60 to 900 stitches per minute, forward and reverse. At 60 it must still push through folded denim, which means up to 8 A for a second while barely turning.
- The motor swings between almost stalled and unloaded within every stitch. I want speed held well enough that slow sewing doesn't surge.
- It has to stop with the needle up, within two stitches from full speed. The turning parts then hold around 5 J, and the adapter will not take energy back.

**Stitch width and feed**
- Two small bipolar steppers, up to 0.8 A per phase, about 6 ohm per phase, current adjustable for different machines. Quiet when standing still, since the user sits half a metre away.
- Each has a home switch or optical flag.
- They may move only while the needle is clear of the cloth. At 900 stitches a minute that window is about 27 ms, and a move can be 20 full steps. Moving late bends a needle.

**Sensors and switches**
- Two slotted optical sensors on the needle shaft, bare LED and phototransistor. A two-channel encoder on the motor, 5 V open-collector, 32 lines per turn, so nearly 4 kHz at full speed.
- Foot-down, bobbin-winding and thread-break contacts. These are old, low-current and often oxidised. They need enough current through them to stay reliable, and I'd like the board to show which one it thinks is open.
- Pedal on a 2 m cord with a plug: a variable resistance of about 5 to 50 kohm, plus a separate contact that closes when it is pressed. People unplug it while the machine is on.

**User panel and data**
- One 30 cm cable to a small 3.3 V SPI display, eight buttons and two rotary knobs.
- 12 V, 5 W LED lamp output, dimmable without visible flicker.
- USB-C to load firmware and stitch patterns. It carries data only and must be safe with the 36 V supply on or off. Allow at least 4 MB for patterns.

**Safety**
- When the pedal is released the needle may finish its stitch and park up, for one second at most. After that it must not be driven, even if the processor has hung or any one transistor has failed short. This must not depend on software, and the pedal contact must act directly.
- The same goes for the foot being up, except when winding a bobbin, when the needle is declutched.
- An unplugged, shorted or broken pedal cord means stop.
- If the pedal is already pressed at power-on, or when power returns after a dip, nothing moves until it has been released once.
- If the motor is driven and the encoder reports nothing, cut the motor within 100 ms.
- Show the reason for every stop on the display. A silent refusal to run is what makes the original boards impossible to repair.

**What has gone wrong before**

On my first attempt the motor and the shaft sensors shared a harness. Brush noise and the chopped motor current added false edges, and the steppers moved with the needle down. That harness stays, about 60 cm long, because it is moulded into the machine. Lint also builds up static on the moving fabric, and it discharges into the needle bar and the panel.

The other old failure is cracked joints at the connectors, after years of vibration and of people tugging plugs. Heavy connectors should be held by more than their solder pads, and motor, stepper and sensor plugs must not fit in each other's place.

**Mechanical**
- The space is a narrow bay inside the machine's pillar, 170 x 75 mm, with 25 mm above the board. No fan, lint everywhere, up to 45 °C inside.
- All machine wiring leaves along one long side. USB, 36 V input and the pedal socket are at one short end.

Processor, drivers, the braking method and the form of the hardware interlock are yours to choose. I need a debug connector and labelled test points for the interlock signals. Embroidery, a servo upgrade and anything on the mains side are out of scope.
