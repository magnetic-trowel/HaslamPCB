# 48 V drive for my plywood router, all three axes

My home-built CNC router has three NEMA 23 motors and three boxed drives in a nest of wiring. I'd like one board instead.

Each motor is a two-phase stepper, 4 A peak per phase. All three can move at once. They run from a 48 V, 350 W enclosed supply that shuts down and latches off if its output is pushed to about 55 V. Motor cables are 4 m.

Control is step, direction and enable per axis from any motion controller, 3.3 or 5 V, up to 200 kHz steps. I want current and microstepping set on the board, per axis, without a computer attached.

Two things killed my earlier attempt with plug-in driver modules:

- **Heat.** They cooked at half this current. I'm guessing 12 to 15 W for the whole board. It gets a 60 mm fan and can bolt to an aluminium plate, in a dusty 40 °C cabinet.
- **Stopping.** When everything brakes together, up to 2 J comes back from the motors and screws. That must not trip the supply or kill the transistors.

An overload, shorted motor lead or overheating on any axis should stop all three, since two axes carrying on would ruin the sheet. Show which axis and why with LEDs, give the controller one fault signal, and stay stopped until I reset it. If the controller is unplugged, the motors stay off.

Pluggable motor connectors, please.
