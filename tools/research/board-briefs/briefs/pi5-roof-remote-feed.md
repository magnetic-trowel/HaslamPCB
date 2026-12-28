# Feeding a Raspberry Pi 5 on a barn roof

My thesis project is a swift-nest camera: a Raspberry Pi 5 in a sealed box on a barn roof, with 30 m of cable down to the nearest socket. The plan is a 24 V supply on the ground and a small converter board beside the Pi.

The cable is plain 2 x 0.5 mm² twin. That is about 2.1 ohms there and back, so at full load your board sees roughly 21 V, and close to 24 V when the Pi idles. The supply gets plugged in live, and the roof sees thunderstorms.

The Pi needs 5.1 V at up to 5 A, delivered through its 40-pin header on a lead of about 10 cm. I want 5.0 to 5.2 V measured on the header pins, idle or flat out. A decent ready-made module wasn't enough: 20 milliohms of plug and wire loses 0.1 V at 5 A. The load also jumps from 1 A to 4 A without warning, and the dip must stay above 4.9 V.

If any wire in that short lead comes loose, the Pi must not see more than 5.5 V.

There is no airflow and the box reaches 60 °C inside, so please keep the loss under 2.5 W at full load. Two layers if that works. I'll set the Pi's software to accept a 5 A supply.
