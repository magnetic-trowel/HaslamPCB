# 64-light sequencer for a surface-imaging dome

**Purpose.** Museum photo station. Object under a dome, camera above, 64 white LEDs around. One LED on, one photo, next LED, 64 times. Software recovers surface relief from the set. Operators are conservators and volunteers. Target: under two minutes per object at exposures up to 1 s, untouched.

**Lights.** 64 single 3 W emitters, 2.8 to 3.6 V, wired as an 8 x 8 matrix. Sixteen loom wires, 1 to 3 m, different length to every light. Looms are made by volunteers, so use pluggable through-hole connectors.

**Current.** One LED at a time, 150 mA to 1 A, set once per session. Low end is for microscope work. Same current at all 64 positions within 1 %, regardless of wire length. Steady DC during exposure; PWM shows as banding at short shutter times.

**Darkness.** This is why the old controller is being replaced. Several LEDs lit when one was selected, and the relief data was wrong. Unselected LEDs: under 5 µA each from the moment the shutter opens, including whatever charge the loom holds from the previous step. These emitters also aren't built for reverse voltage; keep it under 5 V on every one.

**Camera.** 2.5 mm remote jack, separate focus and shutter contacts, isolated from everything else. It times its own exposure (1/200 s to 2 s); the light must be steady before the shutter opens and stay on until it closes. Delays and lit time adjustable per camera.

**Fault behaviour.** LEDs are on small stars with no real heatsink, sized for short flashes. No LED stays on longer than 5 s whatever the firmware is doing. One shorted or open light must be reported by position and must not stop the other 63 from being checked.

**Control.** USB to a PC for setup and firmware. Start and stop buttons and a progress light so it can run with no PC.

**Power.** 12 V, 2 A plug-in brick. Dropping 12 V straight down to one LED at 1 A leaves about 8 W on the board during long exposures. Closed plastic box, no fan.

**Build.** Two layers. Connectors for the loom on one side, camera, USB and power on the other. Out of scope: the dome, the loom, image processing.
