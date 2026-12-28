# 100 amp coil switch that lets go in a tenth of a millisecond

A pair of water-cooled coils round a vacuum chamber carries 100 A, and for each shot of a cold-atom experiment that current has to stop dead. Right now it dies away over milliseconds and the picture is ruined.

What's there: a bench supply set to 100 A with its voltage limit at 12 V, 3 m of heavy cable, then the coils, which with their leads measure 120 microhenries and 40 milliohms. The board goes in line.

The job:

- Carry 100 A all day without cooking.
- When the trigger drops, get the coil under 1 A within 100 microseconds and leave it there, no ringing. Switching on can take a few milliseconds.
- Do that every five seconds in normal running, twice a second when they're lining things up.

There's 0.6 joule in the coils every time, and it has to go somewhere it won't slowly kill a part. The last one we had just let the transistors take it. After a month one went short and the coils stayed on. The coil insulation is good for 500 V, so there's room to let the voltage rise.

The trigger is a 5 V signal on a BNC from the timing rack: high is on, low or unplugged is off. That rack must not share a ground with the coil circuit; when it did, every shot upset the lasers.

It also needs to watch itself. Without water the coils burn out in seconds, so a flow switch and a thermal cut-out, both contacts that open on trouble, must shut it down whatever else is going on. If the current doesn't stop when told, or takes too long, I want a red light and a contact that opens to trip the supply's own interlock. Faults stay latched until somebody presses reset.

I can give you a water-cooled plate at 20 °C to bolt hot parts to; 80 W at most. M8 studs for the big cables, a separate 24 V supply for the electronics, and a cover over anything that jumps to high voltage. How it's switched and where the energy goes, I leave to you.
