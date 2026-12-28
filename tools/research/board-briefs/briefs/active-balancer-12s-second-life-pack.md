# Active balancer for a 12-cell bank of second-hand LiFePO4 cells

The telecoms and refrigeration controls at our cold store ride on a 12-cell, 200 Ah LiFePO4 bank built from second-hand prismatic cells, and the cells don't match: the weakest measures about 175 Ah, the best about 205. The bank stops when the weakest cell stops. Our BMS has 100 mA bleed resistors, which would need more than a week to shift a 20 Ah difference, and all they do is turn it into heat. I want a board that moves charge between any one cell and the pack, in either direction, at up to 5 A on the cell side. That gets through 20 Ah in about four hours.

The BMS stays in charge. It measures the cells over its own thin sense wires and decides which cells give and which receive. The new board takes those orders, carries them out, and refuses the ones that would do harm.

**What it connects to**

- Thirteen balance leads to the bank, about 1.5 m of 2.5 mm² each, through something that can't be plugged in backwards or shifted by one. We fit a 15 A fuse at each cell lug to protect the wire.
- The BMS over RS-485 at 115.2 kbit/s, 3 m of cable, isolated from the pack. The BMS can supply 5 V at up to 50 mA for its side of the isolation.
- An enable input from our maintenance switch, a dry contact, that stops all power transfer without any software taking part.

The board feeds itself from the bank. A cell normally lives between 2.5 and 3.65 V, so the stack is 30 to 43.8 V, with an inverter hanging on it that puts ripple and load steps on everything.

Up to six channels should run at the full 5 A at once, any six in any mix of directions, for hours. If all twelve are asked for, it may turn the current down. I'd like 90 % or better transfer efficiency, measured at the board's terminals at 5 A and a 3.3 V cell. That is still about 1.6 W of heat per channel and 10 W for the board, in a closed steel cabinet that reaches 45 °C, with no fan, because fans are what I get called out for. Mount it on standoffs against the cabinet's back plate, no larger than 300 x 200 mm and 40 mm tall. When idle it must take less than 500 µA from the bank, and take it evenly from all twelve cells. A balancer that unbalances the pack over a quiet winter is no use to me.

**How these things have failed on us**

The last balancer died during installation. The electrician landed the leads in the wrong order and the input chips went one after another. Any order of connection, with the bank live, has to be survivable, including one lead left off until last. So does a lead coming loose while the channels on either side of it are running, because the current then has nowhere to go and the voltage on that tap can run away.

These cells can push thousands of amps into a short. If a transistor fails in one channel, that channel should disconnect itself safely, its neighbours should carry on, and the damage should stay in one spot on the board. I want to be able to replace that channel's fuse with a soldering iron.

Every channel has to stop by itself if its cell goes above 3.65 V or below 2.5 V, if it gets too hot, or if the BMS has been silent for five seconds. The voltage limits must not depend on the microcontroller being alive. Bear in mind that the balance leads carry the balancing current. Two neighbouring cells working in opposite directions put 10 A through the lead they share, which is worth more than 100 mV, so a reading taken while running is not the cell's real voltage.

Each channel needs a light I can read through the cabinet window: idle, giving, receiving, faulted. Idle can be a brief blink now and then, to stay inside the 500 µA. The board should also report per-channel state, its own cell voltage readings and a few temperatures to the BMS.

The converter arrangement is up to you, and so is whether each cell trades with the whole stack or with a large overlapping part of it, provided charge can get from any cell to any other. Our own people will write the firmware, so choose any common microcontroller. Charging the bank, the main contactor and state-of-charge estimation all stay with the BMS.
