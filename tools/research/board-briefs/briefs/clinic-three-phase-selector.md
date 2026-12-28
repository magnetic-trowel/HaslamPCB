# Best-of-three phase selector for a rural clinic

Most of the small clinics I wire have a three-phase service, and on any given evening one phase is down at 160 V, one is missing and one is fine. I want a board that watches all three phases, puts the clinic's one 16 A circuit on a good one, and moves it when that phase goes bad.

In come L1, L2, L3 and neutral, 230 V 50 Hz, each phase through its own 16 A fuse. Out goes one switched live. The board only needs a tap from neutral. Terminals must take 4 mm² wire. On the circuit are lights, a computer, a steriliser and two fridges, so expect the full 16 A for half an hour at a time, and compressor starts of around 60 A for a fraction of a second.

How I'd like it to behave:

- A phase is usable between 200 and 250 V. Let go below 190 V or above 260 V, but ride through a dip shorter than about half a second.
- Above 280 V, let go within a tenth of a second.
- Don't hop about. Stay on a working phase even if another looks slightly better.
- A gap of a few seconds at changeover is fine. Where fridges are on the circuit, I set a switch that makes it wait four minutes before reconnecting.
- One lamp per phase, one for output and one for fault, plus a volt-free contact for an alarm bell (24 V, 1 A).

The thing that must never happen is two phases joined. That is a 400 V short in a box on a clinic wall. Contacts do weld, usually on a compressor start. So whatever a processor thinks, or if it has crashed, only one contact can ever be told to close, and none may close until the board has actually checked that the last one opened. A fridge motor running down keeps the line alive for a moment, so don't mistake that for a weld, or the other way round. If a contact has welded, stay put, close nothing else and call for help.

The board has to feed itself from whichever phase is alive, down to 120 V on just one of them. It also has to survive the neutral coming off at the pole, which happens. Then a phase can sit near 400 V against our neutral for hours. The board, including anything fitted for surges, must take that without burning, and must have let the clinic go. Lines are overhead and there is a lot of lightning.

It lives in a closed steel box on an outside wall, up to 45 °C around it and dusty. No fan. At 16 A the contacts and copper make their own heat, and I don't want that cooking the parts that measure. Between any two phases treat the spacing as a 400 V job with dirt on the board. The lamps, switch and bell contact are where fingers go, so they must be safely separated from the mains.

Keep it within 160 x 120 mm to suit the box. Mains in along one long edge and the low-voltage bits on the opposite one. Use a common power relay I can replace locally. Whether there's a processor, how you sense the volts and how you prove a contact is open I leave to you.
