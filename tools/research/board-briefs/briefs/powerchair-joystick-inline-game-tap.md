# Inline USB tap for a power-chair joystick

Existing adapters turn a chair joystick into a game controller, only once unplugged from the chair. This box stays in the cable.

Connections:

- DB9 female for the joystick, DB9 male to the chair, all nine lines through. Pins: 1 speed, 2 direction, 3 reference, 5 detect, 6 fifth switch, 7 and 9 12 V, 8 ground.
- Speed and direction rest near 6 V and move about 1 V either way. Read them against reference. Source impedance up to 10 kohm.
- USB full speed to a PC or adaptive controller, as an HID joystick.
- Two 3.5 mm ability-switch jacks as fire buttons.

Lever:

- DRIVE: joystick reaches the chair. USB still reports, so a therapist can watch the stick.
- GAME: speed, direction and detect are opened to the chair, which stops with a joystick fault until power-cycled but still powers the joystick.

Losing or restoring power must never move the selection.

The tap may not shift speed, direction or reference by more than 1 mV, USB powered or not. Small offsets make a chair creep. With one part failed, stay under 5 mV.

Read the stick to 0.5 % of travel with the motors running. The host may be mains powered, so isolate chair from USB. Power the tap from USB only.

Fits a 100 x 60 mm box under an armrest.

For clinic trials; no medical certification.
