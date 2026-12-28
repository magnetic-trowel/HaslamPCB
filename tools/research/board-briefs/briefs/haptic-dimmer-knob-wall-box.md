# Motorised haptic dimmer knob for a wall-switch box

A knob that replaces a wall dimmer and controls smart bulbs over the air. A small gimbal motor behind it creates the clicks, the end stops and the spring-back in software; pressing the knob toggles the light. It does not switch or dim the mains itself.

**Mains side**
- 220-240 V, 50 Hz, live and neutral both present, on screw or lever terminals for 1.5 mm² solid wire
- The user touches the knob, and its metal shaft and motor connect to the low-voltage circuit: reinforced isolation, no exceptions
- No fire or shock after a fault, and it survives ordinary household surges
- Below 1 W from the wall when nobody is touching it

**Motor and sensing**
- Three-phase gimbal motor, a common type about 35 mm across, run from about 5 V, 0.5 A peak
- A click lasts 20-40 ms. Leaning on an end stop can demand 2.5 W for three seconds before firmware backs off, and the radio must stay up throughout
- Absolute knob angle, resolved to 0.1 degree or finer, from a magnet on the shaft; torque loop at 1 kHz or faster
- Press detection at about 5 N from strain in the knob's mounting. The signal is microvolts, a few centimetres from the motor currents. A hard twist or a strong click must never register as a press

**Control and radio**
- ESP32 family, running ESPHome over Wi-Fi
- The wall plate may be metal, and the box is full of wiring. It must still reach an access point two rooms away dependably
- Dim ring of light around the knob, and flashing access without opening the mains side

**Mechanical**
- One round board, 52 mm diameter at most, both sides usable, for a 60 mm European flush box
- Everything behind the wall plate, terminals and motor excluded, within 24 mm of depth
- Wires enter from the rear. The motor bolts to the front, centred, with its shaft on the board's axis
- Still air in the wall, up to 40 °C

The supply can be a bought module or a discrete design. Angle sensor, strain sensing method and antenna position are also yours to choose.
