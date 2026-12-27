# Lock driver that gives the charging cable back when the wallbox dies

On an AC car charger with a Type 2 socket, the driver brings their own cable, and a small 12 V actuator pushes a pin into the plug while the car charges. When the power goes out or the controller locks up, the pin stays where it is. I get called out at night to pull a string on an emergency release behind a screwed cover while somebody stands in the rain wanting to drive home. I want an add-on board between the controller and the actuator that makes that call-out go away.

In normal life the controller asks for lock or unlock, the board drives the motor one way or the other, checks the position switch in the actuator, and reports "locked" or "fault" back. When the 12 V supply disappears, or the controller stops showing signs of life, the board has to release the cable by itself from energy it carries on board.

**The actuators.** I meet several makes. They are all two motor wires plus a position switch, on a lead up to 1.5 m that is bundled with the 32 A mains wiring. A typical one draws 0.25 A at 12 V while moving, accepts 9 to 16 V, wants a pulse of about 600 ms and then a 3 second pause before the next one. Jammed or at the end stop it can pull 1.5 A, and the maker allows that for one second at most, whatever goes wrong with the electronics. Some versions are only rated for 1 A. Polarity, pulse length, current ceiling and whether the switch is open or closed when locked all differ, so I need to set those on site without a laptop. The board should tell a completed stroke from a jammed pin, an unplugged actuator or a broken switch wire.

**What else connects**
- 12 V from the charger's own supply. Only 500 mA of it is spare, so motor pulses can't simply be passed on to it.
- From the controller: a lock request and a heartbeat, 3.3 or 5 V logic, 30 cm of wire. Back to it: locked, fault, and "backup ready".
- A mirror contact on the mains contactor: bare, and closed only when the main contacts have really opened.
- A relay contact in series with the 12 V contactor coil, 1 A, so this board can refuse or withdraw permission to charge.

No mains comes onto the board.

**The rules I care about.** The cable must never be released while the contactor is closed. If the heartbeat stops for ten seconds, drop the contactor, see the mirror contact close, then unlock. If the contactor is welded, stay locked and shout about it. If the 12 V fails, wait: half the outages here are blips of a second or less. Anything shorter than 2 seconds should leave the pin alone, and a real outage should have the cable free within 10. If the supply comes back halfway through a release, finish the stroke, keep the contactor off, and let the controller start again from a known state.

The other rule is that the board must not lock unless it already holds enough energy to unlock. After a cold start I can live with two minutes before "backup ready" comes on.

**The energy store.** I'd like supercapacitors, because batteries in a wallbox are dead in three years. Size it for the bad day: ten seconds after the supply has gone it must still deliver two full 600 ms pulses at 12 V and 1.5 A, with the pause in between. A bit over 20 J at the motor is the easy half. It is also 18 W all at once, from cells that are ten years old and at -25 °C, and they sag as soon as you pull on them. In summer the wallbox reaches 60 °C inside, which is what ages them. The board should check now and then, under a real load, whether the bank can still do its job, and drop "backup ready" before it can't.

A small microcontroller is fine for the settings and the health check. But the release after a power failure must still happen when that microcontroller has hung or is resetting. The one-second limit on motor current must not depend on it either.

Watch the switch input. It shares a cable with a motor that gets switched and reversed, next to a contactor that throws spikes every time it opens, and a false "unlocked" stops somebody's charge.

It goes in the free space beside the socket, so no more than 100 x 60 mm and 25 mm tall including the capacitors, with screw holes and pluggable screw terminals. Leave me a clear lamp for each of locked, fault and backup ready, and a push button that does a test release when the car isn't charging. I'll coat it.

How you charge and balance the cells, make the motor voltage and build the hold-off timing is up to you.
