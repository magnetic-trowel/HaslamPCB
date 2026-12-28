# Suspension and brake logger for a downhill bike

Factory downhill teams know what the fork, shock and brakes did in every corner. The amateur racers whose bikes I tune tell me it "felt harsh". I want a logger that lives in the frame triangle, records a run of up to ten minutes, and gives me files I can lay over each other on a laptop.

What plugs into it:

| Sensor | Qty | Signal | Lead |
|---|---|---|---|
| Linear potentiometer, fork (200 mm) and shock (75 mm) | 2 | 5 kΩ, three wires | 1.5 m and 0.5 m |
| Brake line pressure transducer | 2 | 0.5 to 4.5 V, ratiometric to a 5 V supply, 10 mA each | 1 m |
| Axle accelerometer pod, ±200 g, three axes | 2 | three buffered outputs centred on half of a 3.3 V supply and proportional to it, 5 mA each | 1.5 m front, 1 m rear |

I already own all of these, so the board has to suit them. The leads are shielded, zip-tied along the frame, and come through glands to locking connectors on one long edge of the board. A plug in the wrong socket shouldn't kill anything, and neither should a lead that has rubbed through and shorted its supply to the frame: I'd lose that sensor, but not the run.

I need all ten channels at 2000 samples a second with a common sampling instant. The fork can move at 4 m/s, so 100 microseconds of skew between two channels is already 0.4 mm of disagreement. Anything under 10 microseconds is fine. Resolution matters because damping is all about shaft speed, and I get speed by differentiating position. Please keep noise on the fork channel under 10 microns rms with the bike standing still, card writing included. Absolute accuracy of 1 % is plenty. Vibration well above 1 kHz mustn't fold back into the data.

Data goes to a microSD card, and I pull it off over USB-C with the board showing up as a drive. Cards sometimes stop accepting data for a quarter of a second, and that can't leave a hole in the log. The same card draws its write current in lumps, which on my breadboard version came straight through as little steps in fork travel.

Landings are around 20 g at the frame. If the card or battery contact blinks, I can accept losing the last second of data but not the file. The start button is a sealed one on a short lead, with a status LED. A rider in nylon who has just slid off a saddle will touch that button and the sensor housings, so expect real static hits on every lead, and I don't want them restarting the logger mid-run.

Power is one protected lithium-ion pouch cell, about 1200 mAh, on a lead. It should last six hours of logging and charge from USB in an afternoon break, three hours or so.

The box is sealed, so warm inside in summer, and used from 0 to 45 °C. The board can be up to 100 x 50 mm and 15 mm tall, with USB and the card slot together on one short end behind a cover. No wireless and no GPS this time. The processor, converter and supply arrangement are up to you, as long as the processor has an open toolchain.
