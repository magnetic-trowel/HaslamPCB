# Snoop pod for I3C and I2C buses, 1.0 to 3.3 V

Hi,

Here is the little probe I mentioned. We bring up DDR5 sideband, camera and sensor-hub boards, and every time we clip a logic analyser onto the I3C bus, the bus stops working. I'd like a thumb-sized pod that sits at the target, listens to SCL and SDA, and drives the cable for us.

**Target side**

Four connections on short leads: SCL, SDA, ground and the target's I/O rail, anywhere from 1.0 to 3.3 V. The rail is only a reference, so please draw less than 10 µA from it. Loading is the whole point: aim for 3 pF per signal line at the pod's input, 4 pF at the very worst, and that includes whatever ESD protection you add. The pod must never drive the bus. It also mustn't clamp it when the pod is unpowered and the target is running, or feed the target when it's the other way round.

**What I want to see**

I3C runs at 12.5 MHz push-pull, but parts of each frame are open-drain with a slow rising edge, and those are where our bugs live. So give me two outputs per line, one switching near 30 % of the rail and one near 70 %. The time between them tells me which kind of edge it was. Decoding, in-band interrupts included, stays in the analyser software.

SDA setup time can be as little as 3 ns, so keep SCL-to-SDA skew under 2 ns for matching outputs, even on a 1.0 V bus.

**Analyser side**

Four 3.3 V logic signals down a 1 m cable into plain high-impedance inputs, with nothing terminating the far end. Double edges from ringing would look exactly like bus faults. The same cable brings 4.5 to 5.5 V from a USB port; stay below 100 mA. A light for "target rail present" would help.

**The rest is yours**

Cable type, connectors and input devices are up to you. Four fast outputs switching a few centimetres from an input threshold of 300 mV is what I'd worry about. HDR modes are out of scope.

Thanks!
