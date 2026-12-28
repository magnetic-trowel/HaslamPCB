# Latch-up guard card for three satellite payload rails

University satellite, two years in low orbit, commercial chips in the payloads. A particle strike can make such a chip latch: it draws heavy current until its supply is removed, or it burns out. This card feeds three payloads, cuts a latched one off, and tries again. No processor, no programmable logic.

**Rails**

| Input | Full load | Trip between |
|---|---|---|
| 3.3 V | 2 A | 2.5 and 3 A |
| 5 V | 2 A | 2.5 and 3 A |
| Battery, 6.0 to 8.4 V | 3 A | 3.7 and 4.5 A |

- Full load is the end-of-life figure. Radiation slowly raises payload current, and that ageing must never cause endless tripping.
- Loss through the card: under 80 mV per rail at full load.
- A dead short on one output must not pull its input down enough to disturb other users.

**Trip and retry**

- Off within 50 µs of the current passing the trip level.
- Off for about 1 s, then on again, indefinitely.
- Each payload has up to 470 µF across its supply. It must be below 0.2 V before the retry, or the chip may stay latched. Charging it must not count as a new latch-up.

**Failure tolerance, the real point**

- On each rail, any one part of ours failing open, failing short or latching up must leave the payload both powered and protected.
- That covers switches, current sensing, references, timers and whatever supplies the gates. Two of everything will not automatically do it: if the halves disagree, which one is right?
- We want a one-page table of failures and effects.
- Ground testing must reveal any failure the redundancy is hiding.

**Interfaces and mechanics**

- Per rail, one status line to the flight computer, 3.3 V logic, low while tripped. Faults there must not affect the rail.
- 90 x 96 mm stack card with the usual 104-pin connector carrying inputs and status. Each payload has its own locking connector.
- Vacuum, -20 to +60 °C at the four corner standoffs, the only way out for heat. No wet electrolytics.

Connector failures are out of scope. Topology and stack pin assignment are yours.
