# Fixture that plays the bad USB-C cable, on command

Our battery-powered instruments charge over USB-C, and they work with good chargers and good cables. The returns come from the other kind: worn plugs, corroded contacts, a cable with its CC wire hanging on by a strand. Today we test this with a drawer of damaged cables and a technician wiggling them, and no result is repeatable. I want a fixture that sits between a real charger and our product and creates one known fault at a known moment, from a script.

## Connections

- **Charger side:** a USB-C receptacle. The charger, or sometimes a laptop, arrives through its normal cable, either way up.
- **Product side:** a male USB-C plug, on the board edge or on a pigtail of 10 cm or so. A second ordinary cable won't do, because it carries only one CC wire and I need to reach both of the product's CC contacts.
- **Lab PC:** a separate USB port for control, which also powers the fixture. Assume 5 V, 500 mA.
- **Trigger in and trigger out:** 3.3 V logic on BNC, for the scope and our protocol analyser.

With no fault active it should be close to invisible. It carries 5 to 20 V at up to 5 A, adding no more than 20 mΩ in VBUS and 10 mΩ in ground, connector contacts not counted. USB 2.0 passes at 480 Mbit/s. SuperSpeed and sideband pins are not needed. On CC, each end of a PD link is allowed only 200 to 600 pF and our product already uses much of that, so the fixture should add less than 100 pF. It never takes part in the PD conversation.

## Faults

| Where | What |
|---|---|
| CC wire | open; shorted to ground; shorted to VBUS, both hard and through about 1 kΩ |
| Product's second CC contact | left open; loaded like a marked cable (about 1 kΩ); joined to the first |
| VBUS | open; 50, 100 or 250 mΩ extra |
| Ground | 50 or 100 mΩ extra |
| VBUS level | dips of 0.5 to 5 V below the charger, 100 µs to 50 ms, at up to 3 A |
| D+ and D- | open, together |

The "marked cable" load matters more than it looks. Products with their two CC contacts wired together work on plain cables and refuse to charge on marked ones, and that mistake still ships.

VBUS and the CC wire must also bounce: a scripted pattern of opens and closes from 10 µs to 100 ms each, placed to 1 µs and repeating the same way every run. I'd like VBUS voltage, current and both CC voltages recorded at 100 kS/s or better around each event.

## Where I expect trouble

Putting 20 V on a CC pin is the point of the exercise, but it must reach only the side the script names. The other side, the fixture's own CC circuits and the PC must not notice. A product failing this test should be the product's fault.

Opening VBUS at 5 A, with a metre of cable on the charger side, makes a spike. Closing 20 V onto the product's input capacitors can ring to nearly twice that. Real worn contacts do this too, so I don't want the fixture quietly clipping what the product sees, but it has to live through it thousands of times.

The ground resistance only exists if current has no other way home. The connector shells, the USB data ground, the trigger cables and the lab PC all offer one. The control side therefore needs to be isolated from the charger and product, and the shells need some thought.

At 5 A the 250 mΩ setting burns over 6 W. I only need it for 10 seconds in any minute at that current, but a crashed script must not be able to leave it on. Likewise, if the PC disconnects, firmware hangs or fixture power goes away, everything opens and no short remains. If VBUS stays above about 22 V, or current above 7 A, it should disconnect by itself. A VBUS to ground short is deliberately not on the list; please don't make it possible by a wrong combination of switches.

## The rest

It lives on a bench at room temperature, in a plain enclosure with charger and product at opposite ends and the PC and trigger connectors on a long side. I'd like an LED for each active fault, readable from a metre away, and a stop button that opens everything. No forced air.

How you switch, make the resistances, shape the dips and split the work between hardware and firmware is up to you. If one fault makes the fixture much worse as a plain pass-through, tell me and we'll discuss dropping it. 48 V charging, faked e-marker replies and SuperSpeed faults are out of scope.
