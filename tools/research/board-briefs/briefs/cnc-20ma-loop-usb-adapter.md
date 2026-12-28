# USB to 20 mA current-loop adapter for feeding old CNC controls

Five of the eleven machines in our shop have controls from the early eighties that only take programs over a 20 mA current loop. The iron is fine and nobody is going to replace it. What stops us is the link. We have bought three kinds of converter, and each works on some machines and not on others, because they all assume which end supplies the current. When one fails mid-program the machine stops in the cut and we scrap the part.

I want one adapter that works on all five, and a couple of identical spares in the drawer.

One side is USB to a Windows 10 or 11 laptop, appearing as an ordinary COM port. The other side is two separate loops, one transmit and one receive, running full duplex from 300 to 9600 baud. We use 7 data bits, even parity, 2 stop bits on most machines. The controls have tiny buffers and send XOFF when they fill, so the adapter must stop sending within two characters of an XOFF arriving, without waiting for Windows to react.

Each loop needs its own switch for active (we supply the 20 mA) or passive (the machine supplies it). All four combinations occur here. Idle is current flowing; an open loop is a break. The details:

- Active: a steady 20 mA into anything from a short to 10 V at our terminals.
- Passive receive: no more than 3 V drop. Above 12 mA is a mark, below 3 mA is a space.
- Passive transmit: switches a loop fed from up to 30 V, dropping under 2 V when on.

Cable runs are up to 100 m of whatever was pulled in at the time, often next to spindle drive wiring. Some controls tie the two loops together inside, some tie one side to machine frame, and frame is not at the laptop's potential. So the loops must float from the laptop and from each other, good for 1 kV against USB. This is for noise and ground differences, not mains safety.

At 9600 baud a bit lasts 104 microseconds. I want marks and spaces to be the right length within 10 microseconds in loops we power, at the end of the full 100 m (call it 10 nF). Where the machine supplies the current, the adapter itself may add no more than 5. Two of the bought converters stretched one edge much more than the other, and it got worse with cable length.

People will wire it wrong. Reversed wires, a shorted loop, an active output on an active input, or 24 V straight across any pair of loop terminals must do no damage, indefinitely.

Everything runs from the USB port, under 400 mA. Please give each loop a light showing that current is actually flowing, separate from any data activity light. It would have saved me hours on the phone.

Loop wires go to screw terminals that take ferrules, with a shield terminal, on the edge opposite the USB connector. The switches must be marked so an operator can read them without a manual. It lives in a small plastic box in a shop at 5 to 45 °C with oil mist in the air. I would rather have a sturdy two-layer board with common parts than something clever that I can't get repaired in ten years.
