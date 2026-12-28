# Milliwatt meter for the micro:bit, for model wind turbines and solar panels

Year 8 build small wind turbines from card and a toy motor, and every group wants to know whose makes the most power. I'd like a board that a micro:bit slots into upright, to show the milliwatts.

The turbine or a small solar panel plugs into two 4 mm banana sockets. A decent turbine gives perhaps 1 V and 20 mA, and the best panel 6 V and 500 mA. The micro:bit needs both voltage and current over I2C, good enough to tell 20 mW from 21. The meter should lose no more than 100 mV at full current, or it spoils the weak turbines.

Pupils also need a knob that varies the load, from nothing up to the full 500 mA, working even at 1 V. A panel at full output puts 3 W into that load, and small fingers will be close.

Now the abuse. Leads go in backwards; a light should say so, with no harm done. Somebody always spins the turbine with a cordless drill, which has given us 20 V and could push an amp. The board must survive that for a minute, and the micro:bit must never notice.

The micro:bit runs from its USB lead and powers the meter, so sip from its 3 V pin. Two layers, please. I need fifteen.
