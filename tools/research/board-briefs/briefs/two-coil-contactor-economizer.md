# Two-coil contactor driver: hard pull-in, cool hold, fast release

This board drives a pair of DC contactors salvaged from a production electric car and reused in home EV conversions. Their coils measure about 1.2 ohm. Put 12 V straight across one and it takes 10 A and turns 120 W into heat, which it will not survive for long. The original car pulled them in hard, then cut the current. Conversion builders need the same behaviour in a small box, with no firmware to load.

**Pull-in.** Full supply across the coil for about 150 ms, adjustable to about 500 ms. Copper resistance moves the current a lot: near 1 ohm at -20 °C, so 14.5 A from a 14.5 V system, and near 1.6 ohm when hot. The feed is fused at 20 A, and both contactors may be requested at the same instant.

**Hold.** About 2.2 A per coil, settable from 1.5 to 3 A. I want the current held, not a duty cycle: a fixed duty that is right on a cold morning at 14.5 V can drop the contactor when the coil is hot and the battery has sagged. Holding both at 2.2 A should take less than 1.5 A from 12 V. Stay above the audible range.

**Release.** When the trigger goes away, coil current has to be gone within 2 ms from hold. These contacts may be opening under load, and a slow release lets them drift apart while the arc eats them. I have not measured inductance; design for 3 to 10 mH and show me how the release time scales. Consider a trigger withdrawn at the end of pull-in. At 14.5 A and 10 mH the coil holds about 1 J, which has to go somewhere without killing a transistor. That case may take 5 ms, and a confused controller may repeat it every few seconds.

Supply is the car's 12 V system: 9 to 16 V in normal use, transients clamped elsewhere to 35 V, and someone will eventually connect it backwards. If it sags below about 8 V, let both contactors go cleanly and start again with a full pull-in on recovery. A contactor sitting half closed is worse than one that opens.

Connections:

- supply and ground, 20 A
- two coils, two wires each, up to 1.5 m of cable; both ends of each coil are free
- two independent triggers, 12 V active high, under 10 mA, up to 5 m of cable; a broken or floating trigger wire means off
- one status output per coil, open-drain, low only while holding current is actually flowing

An earlier hobby board for this job turned its coil fully on with the trigger floating. Design that out.

It lives in a sealed plastic box near the traction battery, -20 to +70 °C ambient, with vibration and no airflow, so hold losses matter more than the brief pull-in. The coil cables carry chopped current past battery-monitoring wires and a car radio, so mind how much of the switching edge leaves the board. Nothing here touches the traction voltage.

Controller choice, clamp method, hold frequency, how the two pull-ins share the supply and how the settings are made are open. Use parts with real distribution stock. Leave test points for both coil currents; I will check release time on a scope before any high voltage is connected.
