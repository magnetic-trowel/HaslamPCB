# Three-zone optical proximity bar for powered doors and gates

Powered barn doors and yard gates should slow before they touch someone. This bar on the leading edge tells the drive that something is near. It is no certified safety device; the pressure edge stays.

**What it must notice**
- Left, centre and right, separately, ten times a second.
- A person in a dark coat from 2 m, down to a hand almost on the window.
- Distance, not brightness: at 1 m a black coat and a white wall should read within about 10 cm of each other, hence infrared time of flight.
- Full sun, flat window, dust and rain.

Please use separate emitters and photodiodes; ready-made ranging modules keep being discontinued.

**Connections**
- One 6-core cable, up to 10 m: supply, RS-485 and an isolated solid-state contact, 30 V, 0.5 A.
- It opens when any zone is inside its trip distance, on a fault, or without power. Trip distances are set over RS-485 and remembered.
- Supply 10 to 30 V DC, often shared with the door motor.

**Fit**
Aluminium channel: board at most 25 x 160 mm, window 15 mm above it, cable at one end. Outdoors, -25 to 60 °C.

**The difficulty**
The echo is a nanoamp or less, while the emitters pulse a hundred milliamps on the same narrow board. Leakage through copper or off the window looks like a nearby object, and drifts with dirt and temperature.
