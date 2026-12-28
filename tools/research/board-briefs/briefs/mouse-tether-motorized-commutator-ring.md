# Ring board for a motorised cable swivel above a mouse arena

Hi,

We record brain signals from mice running freely on a thin cable from the ceiling. The cable twists as the mouse turns, and a mouse is too weak to turn an ordinary slip ring, so a motor does it as soon as the cable pulls.

**The mechanics we have**

A slip ring sits in the middle, with a NEMA14 stepper beside it driving the lower half through a 3:1 gear. Your board is the fixed one on top, a ring with a 36 mm hole for the slip ring body and at most 100 mm across. The rotating half carries a magnet on a sprung holder and two linear Hall sensors, already made. They need 5 V at 10 mA each, rest near 2.5 V and move about 200 mV for the lightest useful pull. Their signals arrive through the slip ring, whose contacts are noisy.

**What passes through**

- Two Intan-type headstage links, each 12 wires on an Omnetics PZN-12 connector: five LVDS pairs at up to 24 MHz, plus the headstage's own 3.3 V and ground from the recording system.
- One 50 ohm coax for a miniature microscope, SMA on the outside, carrying 1.4 Gbit/s video and up to 300 mA of camera power.

The slip ring's loose wires and thin coax also land on the board.

**Control and power**

Our code is for the SAMD21, so keep it. No radio. USB-C from the recording computer does everything, 500 mA at most, and it can sag to 4.5 V at our end. Wall adapters brought mains hum into the recordings. The motor is 8 Ω per phase, takes about 0.25 A in each and must follow one cable turn per second. A BNC gives the recording system 5 V logic, high while the motor moves.

**What worries me**

The headstage signals start as microvolts. Motor current must not find its way into the headstage ground or supply. The stepper also has a strong magnet centimetres away. And mice hear up to around 70 kHz, so a driver that is silent to us may not be to them. Switch the motor off when nothing is turning.

Everything between USB and the motor is your choice.
