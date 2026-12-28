# 12S, 200 A power module with DroneCAN for survey and spray multirotors

Hi, here is the board we talked about. We build multirotors of 10 to 25 kg, all on 12S packs. Every aircraft needs one inline module between the pack and the ESCs that carries the whole current, measures it honestly and feeds the autopilot. The ready-made ones are either too small for us or upset the compass.

**Main current**

The pack is 50.4 V full, 52.2 V if someone uses high-voltage cells, and can sag to 32 V at the end of a hard flight. Expect 60 to 80 A in the hover, 120 A continuous as the design figure, and 200 A for 10 seconds. Both pack leads and both ESC feeds land on the board as 8 AWG silicone wire, soldered or lugged. The module sits under a hood with about 2 m/s of air moving past it on a 40 °C day, and nothing on it should pass 100 °C at 120 A. Copper bars soldered to the board are fine with me.

People do plug in without an anti-spark connector, straight into a bank of discharged ESC capacitors, and hard braking pushes current back into the pack. The electronics have to shrug off the spikes from both.

**Measurement**

Current within 1 % of reading above 10 A, and within 100 mA below that, after one calibration on the bench. It should still hold after ten minutes at 100 A. Charge used is what decides when we land, so a zero that wanders with heat is worse than a bit of noise. At the bottom end the signal is tiny, and it sits beside hot copper and two switching converters. Pack voltage to 0.5 %.

**Autopilot power**

Two separate 5.3 V outputs, 3 A each, going to the autopilot's two power inputs over 40 cm cables. Typical load is about 1.5 A each. No single failure should take out both, and a converter that fails short must not put pack voltage on the autopilot, whose 5 V input cuts out at around 5.7 V. The autopilot does its own switching between the two, so don't join them. Tell me which connector you picked and I'll make the cables.

**CAN**

DroneCAN at 1 Mbit/s, two 4-pin JST GH connectors so the bus can pass through, and termination I can switch on or off. I want to run ArduPilot's AP_Periph firmware, so please choose an STM32 it already supports. Report volts, amps, charge used and board temperature, plus the health of each 5.3 V output. Bring out SWD.

**The compass**

It lives on a mast 250 mm above this board. What hurts it is steady current going round an open loop, and neither software filtering nor an aluminium cover removes that. My target is under 1 µT at the compass from the board and its terminals at 120 A. That should shape how the current goes in, across and out from the start.

**Size**

The gap between the frame plates takes a board of 90 x 55 mm, with 15 mm of height above it and 5 mm below. Pack wires enter at one short end and ESC wires leave at the other. Light conformal coat, since spray mist gets everywhere.

Sensing method, converters, copper weight and layer count are up to you. I don't need a main switch, per-ESC outputs or a servo supply.
