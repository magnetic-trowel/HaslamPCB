# Ceiling thermal camera on one Ethernet cable

Hi,

We want a round thermal camera on the ceiling above switchgear, battery racks and kitchen lines, watching for overheating. At 160 x 120 pixels nobody can be recognised, which is why the sites agreed to it.

## What it does

A FLIR Lepton 3.5 looks straight down from the centre. A microcontroller reads it, serves the live picture and a settings page over 100 Mbit Ethernet, and checks up to eight zones against limits. An alarm also opens a relay contact, 24 V at 1 A, wired into the customer's earthed panel. No server or cloud. Every raw frame should get through, about 9 a second; the Lepton loses its place if its video isn't collected promptly, whatever the network is doing.

## Power

Ordinary 802.3af PoE and nothing else, isolated from everything a person or panel can touch. Please aim for under 2 W average from the cable. The Lepton needs about 150 mW, but jumps to roughly 800 mW whenever its shutter moves.

## The housing

A sealed plastic puck with no vents, for rooms at 0 to 45 °C. The board is a disc of 80 mm at most, with the lens within 1 mm of its centre. The cable drops in from the ceiling side through a gland. Inside I'd like an RJ45, a USB service port and a reset button I can reach with the lid off, and a status LED that the lens can't see.

## The difficult bit

The camera can see its own electronics' heat. The first mock-up had the power converter on one side, and a blank wall came out with a warm edge that crept for an hour. FLIR's advice is that heat reaching the module should be steady and even all round. After a 30 minute warm-up, I want a uniform wall to read within 0.5 °C from side to side, and not to shift when the network gets busy. Its sensor supply is fussy too: 30 mV peak to peak is the datasheet limit, and we saw faint banding well before that.

Absolute accuracy is only about 5 °C and we'll calibrate each unit. We supply the Lepton, housing and window; the rest is up to you.

Thanks!
