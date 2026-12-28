# Two floating 5 V sensor supplies from a 48 V machine rail

We have a packaging machine with two analogue sensor heads bolted to different parts of the frame. Both take 5 V from converters that share the 48 V return, and the ground current between them shows up in the readings as a slow wander whenever the conveyor drives work. I want each head on its own floating supply.

Input is the machine's 48 V rail. It moves between 36 and 60 V in normal use, with spikes to about 80 V, a millisecond or so long, when the drives brake, and arrives on a pluggable terminal from a 5 A fused feed. Output is two ports of 5 V at up to 200 mA each. Each must be isolated from the 48 V side and from the other port. This is functional isolation to break loops, not a safety barrier: 500 V DC for a minute between any two of the three sides is the production test.

The loads are independent. One head may be drawing its full 200 mA while the other idles at 5 mA or is unplugged altogether, and both ports still have to be within 5% of 5 V. Our last attempt regulated one winding and hoped the other would follow. It sat at 6.8 V with nothing connected and took a sensor with it.

If one port is shorted, I accept the other dropping out, but nothing may be damaged and both should return unaided once the short clears.

The heads resolve a few hundred microvolts, so ripple below 20 mV peak to peak matters. So does whatever switching noise the transformer pushes across the barrier, because that current ends up flowing through the very sensor cables we are trying to clean up. Those cables are 3 m long.

I don't want an optocoupler in the regulation loop. We have replaced enough aged ones.

It goes in a sealed control box at up to 60 °C with no airflow, so keep the losses under 1 W. Around 70 x 45 mm would suit the DIN carrier we use, with input at one end and the ports at the other. I'd prefer an off-the-shelf transformer, one or two as you see fit; the rest is up to you.
