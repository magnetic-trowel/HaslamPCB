# Handheld ultrasound backfat gauge for pigs and sheep

## The job

Our breeding group picks replacement stock partly on how thick the fat is over the loin. Today we borrow a scanner, or guess with a hand. We want a pocket gauge that one person can press to a clipped, gelled patch of skin on a restrained animal, hold for a few seconds, and read in millimetres. It is for livestock only, never for people.

A pig's backfat is not one slab. There is skin, then two and often three layers of fat with thin membranes between them, then muscle. The cheaper gauges tend to miss the third layer and report the animal as leaner than it is. So the board must record the echo trace, not just the time of the first echo over a threshold. The screen should show the trace with the detected boundaries marked, so the operator can see when contact is poor. If we can trust the boundary it picked, the project has worked.

## The probe

One single-element contact transducer, sending and receiving on the same coax, about 1 m long with a BNC at the instrument. We have 2.25 MHz and 3.5 MHz versions, well damped. Treat the probe as roughly 1 nF with a few tens of ohms in series. It wants a pulse of about 100 V peak, matched to half a cycle of the probe in use (about 140 to 220 ns). Edges of 20 to 40 ns are plenty.

## What it has to measure

- Boundaries from 3 to 60 mm deep, shown to 0.5 mm and good to 1 mm on a test block.
- Two boundaries 2 mm apart should show as two.
- Sound travels at about 1450 m/s in fat, so 3 mm comes back after only 4 µs and 60 mm after about 83 µs. The speed varies with the animal, so the operator must be able to adjust it.
- The strongest shallow echoes may be around 100 mV at the connector. The faint, deep ones can be tens of microvolts, and we would like to see 50 µV without averaging. Averaging repeated pulses, up to about 1000 per second, can help beyond that.

## Where I expect the trouble

The 100 V pulse and the 50 µV echo use the same wire. The receiver has to survive every pulse, including with the probe unplugged or its cable shorted, and then be settled again within 3 µs of the pulse. If it is still crawling out of overload, the skin and first fat layer on a sheep disappear, and lean sheep are exactly the ones we care about.

After that, gain needs to rise with depth, by 40 dB or more over the record. A step or a glitch as it changes would look like a membrane, so the ramp has to be smooth and repeatable.

The high-voltage supply sits a few centimetres from the receiver and its switching lands close to the band we listen to. The same goes for the display and the processor. You are free to stop things during the 100 µs that matter.

## Power

One internal lithium-ion cell, about 2000 mAh, charged over USB-C from any ordinary 5 V charger. The cell voltage runs from 4.2 V down to 3.2 V. We need 500 readings, about ten seconds each, spread over an eight-hour day, with the gauge idling between animals. Keep it under 1.5 W while reading. It should measure normally with the charger unplugged; I do not mind if it refuses to measure while plugged in.

The high voltage should be off unless a reading is in progress, fall below 30 V within a second of stopping, and store no more energy than the pulse needs.

## Controls and data

A small colour SPI display, two buttons and a buzzer, all worked with gloves on. It should store at least 1000 readings with their traces and hand them over by USB. No wireless. Processor choice is yours, but it must drive the display and process a trace fast enough to refresh ten times a second.

## Housing

It goes in a sealed, wipe-down handheld case, so nothing vents and it will be washed. The board can be at most 110 x 60 mm, with the BNC on one short end and USB behind a plug at the other. Display and buttons face the operator, with the battery behind the board. Sheds run from -5 to 40 °C, and static from fleece and plastic flooring is a fact of life at the probe connector.

## Up to you

How you make the pulse, protect the receiver and sweep the gain; whether you digitise the raw echo or detect it first, provided the 2 mm separation holds; and the converter and its rate. The transducer, case and final fat-finding software are ours, though I would like a test point where a scope can see the amplified echo.
