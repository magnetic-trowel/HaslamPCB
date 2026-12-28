# Four-fan tray controller with tach feedback and RS-485

I look after about sixty equipment cabinets in a factory, each cooled by a 1U tray holding four 120 mm fans in a two-by-two square. The fans run flat out all the time and we learn that one has died when something above it overheats. I want a controller board in each tray that sets the fan speeds, notices a failing fan and reports to our monitoring PC.

Power is the cabinet's 24 V DC supply, 21.6 to 26.4 V at our terminals, through a 20 A fuse. The same supply runs contactor coils, so it carries spikes, and somebody will eventually connect it backwards. Neither should cost us a board.

The fans are ordinary four-wire 24 V types that need 20.4 to 27.6 V. Each takes 0.8 A at full speed, 3.2 A for the four, and each draws twice its running current for the first second after a start. Start them one after another. Speed is set by a 25 kHz PWM input that the fan pulls up to 5 V itself, and with that wire open the fan runs at full speed. The tach is an open-collector output giving two pulses per turn, at up to 10,000 rpm. Each fan gets its own locking four-way connector on a lead of about 40 cm.

I want each fan switched separately, so that a jammed or shorted one can be turned off while the other three carry on. Report speed to 1 % and current to about 10 % for every fan. The current matters because a worn bearing shows up there before the speed drops.

Our previous board switched the negative lead of each fan. With a fan turned off, 24 V found its way back through the tach and PWM wires and killed processor pins. The tach counts of the running fans also jumped whenever motor current was high.

Communication is Modbus RTU over two-wire RS-485 at 19,200 baud, up to 16 trays on a 40 m daisy chain, so I need an in and an out connector and a way to terminate the last tray. The trays in a row run from different supplies whose 0 V can sit 50 V apart, and the cable carries a 0 V reference as a third wire, so the whole bus side, that wire included, must be isolated from the rest of the board and withstand 2.5 kV RMS for a minute.

A 10k NTC on a 50 cm lead measures the exhaust air. If the bus goes quiet for a minute, the board should control the fans from that temperature alone. If the firmware hangs, the fans must go to full speed, not stop. We write our firmware for the STM32G0 family, so please use one of those, with a programming header.

The board sits in the strip beside the fans, out of the airflow, where the air reaches 55 °C. It can be at most 140 x 80 mm, with nothing taller than 25 mm. One long edge faces the cabinet door and carries the two bus connectors, a green status LED and a four-way DIP switch that sets the Modbus address, 1 to 16. Power and fan connectors go on the opposite edge.

Two layers would be good for cost if the currents and the heat allow it. How the fans are switched and protected, how current is measured and how the low-voltage rails are made are up to you.
