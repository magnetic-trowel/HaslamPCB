# Pneumatic control board for a four-finger soft gripper

The gripper in our soft-robotics lab runs from a shoebox of breakout modules, tubing and zip ties, and every new student spends a week rebuilding it. I want one board that screws flat onto a 3D-printed air manifold, with the sensors plugging into the manifold instead of hanging on tubes.

The gripper has four silicone fingers. Each finger has two small 12 V solenoid valves: a normally closed one from the pressure gallery, and a normally open one to the exhaust gallery. So with everything off, the fingers let go. One diaphragm pump feeds the pressure gallery and a second one can pull the exhaust gallery below atmosphere for a faster release; stopped, it lets air out through itself. The valves and pumps bolt to the manifold beside the board and plug in with 15 cm leads.

There are six pressures to read: the four fingers and the two galleries. The range is -50 to +100 kPa gauge. I'd like 1 kPa accuracy after zeroing at power-up, noise under 0.1 kPa, and every channel at 100 samples per second or better. Use board-mount sensors whose ports push into O-ring sockets in the print. The sockets are a straight row at 20 mm pitch and the face of the print is flat, so the board can be at most 150 x 60 mm. The stock of ported sensors comes and goes, so pick a common type; we can solder those six ourselves.

Electrical bits:

| Load | Current | Note |
|---|---|---|
| Valve, x8 | 170 mA each to pull in | about a third of that is enough to hold |
| Pump, x2, brushed | 600 mA each, running | 2.5 A for a moment at start |

Power is a 12 V, 5 A desktop brick on a barrel jack. Somebody will eventually plug in the wrong one, so reversed polarity or 24 V shouldn't kill it. Pump speed needs to be variable. USB-C goes to a laptop for commands and pressure data, and I'd like to flash firmware with the 12 V off. Any microcontroller with a decent open toolchain is fine.

If USB goes away, the laptop stops talking, or our firmware hangs, everything must switch off within half a second and vent the fingers. I don't want that to depend on the same code that hung.

What has bitten us already:

- Holding a grip means keeping four normally open valves energised, sometimes for an hour. At full voltage that is 8 W into a PLA print that goes soft at about 60 °C, and the sensors drift as the plate warms.
- The pump brushes and the valve switch-off kicks show up in the pressure readings. The sensors will now be centimetres from those wires, so this gets worse unless you plan for it.
- Our last flat-mounted board bowed when we tightened the screws. Two ports leaked and one sensor cracked a solder joint. Screw positions are yours to choose, and I'll print to match.

A light per valve would be lovely for teaching. No battery, no radio, no display. Could you also leave a way to unplug a single valve without taking the board off the manifold?
