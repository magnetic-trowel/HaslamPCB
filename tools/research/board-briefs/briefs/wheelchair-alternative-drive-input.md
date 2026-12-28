# Drive input box for wheelchair users who can't work a joystick

Some clients of our assistive-technology clinic can move only a chin or a finger, or have only their breath, and can't use the joystick on their power chair. I want one box that takes whatever control they can manage and plugs into their own chair in place of the joystick module. It never touches the chair's configuration.

What plugs in on the user's side:

- a sip-and-puff tube, 3 mm bore. Useful range is about 5 kPa either side of room pressure, and a soft puff may be only 0.5 kPa and must be clearly separable from a hard one
- five ability switches on 3.5 mm mono jacks, on leads up to 2 m
- a USB joystick or gamepad (HID, full speed, up to 500 mA at 5 V)
- a two-axis mini analog stick, four wires at 3.3 V, 1 m of cable
- a normally-closed stop button, always fitted
- a laptop by USB for calibration, in the workshop only

On the chair's side there is one four-wire cable: CAN high, CAN low, battery plus and minus. The bus runs at 125 kbit/s, and a drive position goes out every 10 ms. On the chairs we see it is the low-speed fault-tolerant kind of CAN (ISO 11898-3, the TJA1055 family), not the usual high-speed type.

All power comes from that cable. Two lead-acid batteries in series: 24 V nominal, 18 V when tired on a hill, about 30 V on charge, plus motor noise. We may take 5 W. The chair is switched on and off elsewhere; the supply stays live and the bus goes quiet, so parked draw should be under 1 mA. We have burnt transceivers by crossing wires, so any pin of that connector must survive battery voltage on it, in either polarity.

If anything goes wrong, the box must stop commanding motion within 200 ms: a crashed processor, a USB joystick that goes silent, a pulled plug, a dying supply, the stop button. "Stop" means drive frames cease, and the chair then brakes on its own ramp. Two independent parties have to agree before a drive frame can reach the bus, and no single failed part may leave the box repeating the last command. The stop button must work with all firmware dead.

Then a trap from the bench. An ordinary ability switch that has been unplugged looks like one nobody is pressing, and a tube that has fallen off looks like a user breathing normally. With latched forward drive, that client can no longer stop. I need missing plugs detected, and a proposal for the tube.

The user sits on a synthetic cushion and discharges into the switch leads and the metal stick; the laptop may be on a mains charger; the chair's batteries float and share their wiring with the motors. The user side and the chair side must be galvanically separate, including the 5 V for the USB joystick. A 15 kV air discharge to any user connector may cause a stop, but never movement.

The box straps under an armrest: 110 x 70 mm board at most, user connectors on one long side (the laptop port can go elsewhere), chair cable at one end, 0 to 40 °C, rain splashes on the enclosure. A buzzer and three status lights must face the carer behind.

Processors, isolation, pressure sensor and the voting scheme are yours to choose.
