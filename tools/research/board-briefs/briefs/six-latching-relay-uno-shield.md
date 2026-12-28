# Six latching relays on an Uno, run from the laptop

Our maintenance bench has a test rig that switches 24 V solenoid valves, lamps and small fans while an Arduino Uno R3 walks through a sequence. It runs from a laptop's USB port, and I don't want a second supply just to hold relays in. Six ordinary 5 V relays at 70 mA each would hold about 420 mA, nearly everything the port can give.

So I'd like a shield with six latching relays that take current only while they change over.

- Six separate, potential-free contacts on screw terminals, each good for 5 A at up to 30 V DC.
- Everything on the shield runs from the Uno's 5 V pin and may not pull more than 200 mA from it, apart from the blip of small bypass capacitors at plug-in. Sensors need the rest.
- A sketch may ask for all six to change at once. Half a second to get there is fine.
- Leave the I2C pins, the serial pins and at least four analog inputs free.

The other half of the job is knowing the truth. A latching relay stays where it was when the cable is pulled, and it can be knocked over in the toolbox. When the sketch starts it must be able to read where each relay really sits, from a second contact on the relay itself and not from memory. That second contact is built for amps but will carry a logic signal. I've seen contacts like that go flaky after a year of almost no current, so allow for it.

Nothing may move by itself. The Uno's pins float while it resets, and it resets every time the laptop opens the serial port. If the supply sags during a pulse, a relay may end up either way, but the readback must say which.

Six relays on a shield is a squeeze. The board may stick out past the end opposite the USB socket if needed. No metal under it may touch the Uno's USB shell, and the 24 V side needs a clear gap from the laptop's side. A small light per relay, showing the contact and not the command, would be nice.

Relay type and drive method are up to you.
