# Pump and valve driver that runs soaked in oil at 6000 metres

A deep profiling float rises when a pump pushes oil out into a rubber bladder, and sinks when a valve lets it back in. Up to now the drive electronics sat in a titanium housing, with fat motor wires coming out through a costly connector. I want the board out in the oil next to the motor instead. It's clean mineral oil at the same pressure as the sea outside: 600 bar at the bottom, 0 to 30 °C.

**What that does to parts.** Anything with a hollow in it gets crushed. That rules out ordinary aluminium can capacitors, crystals in metal or lidded packages, sealed relays and hollow fuses. Solid moulded parts, ceramic and film capacitors generally come through. Give me a list of any parts you aren't sure of and I'll put samples in our pressure pot. Air trapped under a part is just as bad, so the oil must be able to get in everywhere when we fill it under vacuum.

**The job.** Each trip up, the pump moves about 180 cc in roughly three minutes. That works out near 150 W from the battery. The pack is seven lithium pouch cells in series, 21 to 29.4 V, already living in the same oil, on half a metre of wire. The motor is a three-phase brushless with hall sensors that run on 5 V. Cold oil is thick, so it needs a hard shove to get going: allow 15 A in the motor leads for two seconds, and don't let it go past 20 A if the pump jams. Speed control is enough, one direction only.

The valve is a latching type. It takes 24 V at 1 A for 30 milliseconds, one way to open, the other way to shut, and stays put with no power. A valve left open sinks the float. If the link goes dead during a move or the pack sags, I want the pump stopped and the valve shut, and there has to be enough left on the board to do that even if the pack wire breaks.

**Talking to it.** The main computer stays in a small dry housing, 3 m of thin cable away. Use RS-485 at 115200 baud, isolated from the pack and motor, with the bus side fed 5 V from the computer's end. Timing has to hold well enough for that link, cold and squeezed, without a crystal. Send back motor current, speed, pack voltage, board temperature and the bladder position, which is a 10 k slide potentiometer; 1 % is fine there.

**Between trips** it waits about ten days. Keep it under 100 µA from the pack and have it wake on a message.

**Shape.** It slides into a tube, so 60 mm wide and 140 mm long at most, 20 mm tall with parts. Battery and motor wires at one end, computer cable and sensors at the other.

The oil carries heat away nicely, but I also test on the bench in open air, and it should manage one full three-minute run there. My last supplier's drive lost its big capacitors to the pressure, then the replacement spiked badly enough to kill transistors because nothing had taken over their job.

Which processor, drive chips and transistors you use is up to you.
