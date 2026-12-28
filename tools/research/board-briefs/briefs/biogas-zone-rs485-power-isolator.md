# DIN-rail isolator: RS-485 and sensor power into a biogas gas zone

**Purpose.** Digester plant, smart level and flow sensors on Modbus RTU inside the hazardous area. PLC and 24 V supply in the safe-area cabinet. The unit mounts in the cabinet, feeds the sensors and passes the bus. No spark on the field wiring able to light the gas, whatever fails in the cabinet.

**Protection target.** Intrinsic safety to IEC 60079-11, level of protection ia, gas group IIB. We take it to the certifying body ourselves; the design must be one they can assess. That means it stays safe with any two faults inside it and with mains, 253 V AC, on any safe-side terminal. The plant earth is poor, so safety must not depend on it.

**What the field side may deliver.** The sensors are certified to receive at most 15 V, 300 mA and 1.2 W. That is for supply and bus taken together, since both arrive on one cable with one common and a damaged cable can join them. How the allowance is shared between the two is yours to decide.

**What the field side must do**

- Run up to three sensors, 50 mA in total, on 250 m of 0.75 mm² cable. The furthest one needs 6.5 V to work.
- Carry the bus, half duplex, two-wire, any rate from 9.6 to 115.2 kbaud. The sensors have ordinary RS-485 receivers and drivers. The last one has a 120 ohm terminator that we can fit or leave off; tell us which you want.
- Survive a short on either pair for weeks, then recover by itself. Shorts in wet junction boxes are our commonest fault.

**Safe side**

- 24 V DC nominal, 18 to 32 V in practice, sometimes connected backwards.
- Standard RS-485 to the PLC, two wires and common. The PLC gives no direction signal.
- Lights: power, traffic each way, field fault.

**Where it gets difficult**

- Whatever limits the spark energy also starves the sensors and flattens the bus. There is room for all of it, but only if tolerances, temperature and fault conditions are budgeted before parts are chosen.
- A shorted field cable turns the sensor supply into heat in a narrow closed housing. The standard derates every part that safety relies on, and it counts capacitance the field terminals can see.
- For the mains fault the standard asks for 10 mm creepage and 6 mm clearance across the barrier, less where there is coating or solid insulation. It applies to power and data alike, on inner layers and under parts. We have already rejected one prototype because its data isolator package was too narrow.

**Mechanical.** 22.5 mm DIN-rail housing, one board, roughly 100 x 110 mm. Field terminals at one end, safe terminals at the other; the standard wants 50 mm between them. The plugs must not fit each other's sockets. -20 to +60 °C around the housing. Some hydrogen sulphide in the cabinet air, so the board will be coated.

**Open.** Converter type, isolation technology, how bus direction is sensed, bus biasing, how limiting is done. Four layers acceptable.

**Deliver with the design.** A list of every part safety relies on, with its rating, worst-case stress and assumed failure. The certifier asks for this first.

**Not wanted.** Processor, configuration, isolation between sensors, bus repeater for longer lines.
