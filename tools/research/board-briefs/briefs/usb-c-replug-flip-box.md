# Scripted USB-C unplug and flip box

Our nightly firmware tests stall on one silly step: somebody has to pull the USB-C plug, turn it over and push it back. I want a box that fakes this thousands of times a night.

The PC under test connects to a USB-C socket through an ordinary full-featured cable of up to 0.5 m, inserted either way up. On the other end I want a USB-C plug on the board edge that goes straight into our gadget. A second cable won't do there: it carries only one CC wire, so the gadget would never see a flip.

Closed, it must pass USB 2.0, one 10 Gbit/s USB lane, SBU and CC, with power up to 20 V, 5 A from the PC side. A script opens and closes VBUS, CC, SBU, USB 2.0 and SuperSpeed separately, in any order, timed to 1 ms, and picks the orientation. A separate USB port runs and powers the box.

Two things worry me. At 10 Gbit/s the switches and connectors eat loss the cable already needs, so the link may not train without help. And closing 20 V onto an empty gadget must not upset either end. Drop across the box should stay under 0.25 V at 5 A.

PD negotiation belongs to the PC and gadget; the box mustn't answer or load it. If the box loses its own power, it should look unplugged.
