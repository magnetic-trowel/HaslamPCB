# Drive board for a 100,000 rpm cordless blower

The cordless blowers we use on telecom cabinets die electronics first, so I want a replacement drive.

The motor is a two-pole, three-wire turbine type with no sensors: about 7 µH and 40 milliohms between leads, 100,000 rpm on 25 V, and no faster. The battery is a 6S to 8S lithium-ion pack, 18 to 33.6 V, on 30 cm of wire. It gets hot-plugged.

I need 300 W continuously and 600 W for 20 seconds when the pack is above 22 V, never more than 30 A from the pack. It must start first time, without chattering, and reach full speed within a second. The old drive lost step at the top because it couldn't pick the motor's back-EMF out of the switching noise. At that speed each commutation step lasts only 100 µs.

The trigger is a 10 k variable one with an on/off contact. Tools sit in the van for months, so released it may draw at most 30 µA.

It sits in the 40 mm bore duct behind the motor, so no wider than 36 mm, 90 mm long and 15 mm thick overall, battery wires one end, motor wires the other. That airflow is the only cooling, and it stops when somebody blocks the nozzle. That cooked the last three. A blocked nozzle, a jammed rotor or a flat pack should end in a clean shutdown.
