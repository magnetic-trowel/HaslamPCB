# Marker-tracking camera with its own infrared flash, one cable each

Sixteen identical camera boards round the ceiling of a university movement lab will track people wearing small reflective balls. Each hangs off a single network cable, up to 60 m, from a PoE+ switch (802.3at, so 25.5 W at the camera end).

Our software runs on a Raspberry Pi Compute Module 5. It sends ball positions over gigabit Ethernet. Allow it 12 W when busy. The eye is an AR0234 black-and-white camera head I buy in. It has a 22-way ribbon (four-lane MIPI) and a 2-pin JST-SH plug for a 3.3 V trigger.

The balls bounce light straight back where it came from, so the infrared LEDs (850 nm) must sit in a ring tight round the lens. I want the LEDs on your board, with a 20 mm hole in the middle for the M12 lens and the head fixed behind it by four M2 screws on a 34 mm square. They flash with every picture: 160 W into the LEDs for 200 microseconds, up to 120 times a second. The cable can't give that in one gulp. All sixteen fire at the same instant, and the switch shouldn't notice.

What I'll judge it on:

- All cameras open and flash within 5 microseconds of each other, all day. The switch passes network precision time; no sync cable.
- Every flash as bright as the last, within 2 %, and nearly level from start to finish. Flash length and brightness set from software.
- No stripes or dropped pictures when the LEDs fire. The ribbon will be a couple of centimetres from that current.
- Even with the software crashed or starting up, the LEDs can't stay on longer than 300 microseconds or flash faster than 150 times a second. People look at these.

Heat worries me. We record sound, so no fan. The back shell is aluminium and may touch whatever you like; the room gets to 30 °C. The shell bolts to earthed truss, so keep the network power isolated from it.

The front opening is 120 x 120 mm. Network socket at the bottom edge, plus a status light I can switch off. No Wi-Fi.
