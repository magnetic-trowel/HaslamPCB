# Rotor disc electronics for a spinning tamper mesh

**Need.** A small server that holds signing keys sits inside a cage of ordinary PCB mesh spinning at 1000 rpm. To touch the mesh, an attacker must stop it. This board is the floor of that cage. It watches the mesh and its own rotation, and sends a heartbeat to the stationary side. No heartbeat for 20 ms and the server erases its keys. Stator, motor drive and mesh artwork are ours.

**Mechanics.** Flat disc, 140 mm diameter, vertical shaft. The hub has an 8 mm bore and four M3 screws on a 22 mm circle, and covers both faces out to 15 mm radius. Four upright mesh strips solder to the rim at equal spacing. It spins for years. Balance the layout to 3 g·mm or better on paper, and leave some way to trim the finished disc.

**Mesh.** Two independent loops, 200 to 800 ohm each, running through strips and disc. Alarm on open, on contact between loops, and on a sudden 10 % shift; slow warming must not trip it. Both loops also cover the disc itself, so reserve copper for our pattern.

**Rotation.** Alarm if speed moves more than 10 % from nominal, sensed on the rotor. No magnet or index mark; those can be faked.

**Power.** Light only, no battery, no slip ring. A stator ring gives 10 mW/cm² at 850 nm on a band between 35 and 55 mm radius, lower face. A bracket blacks out 40° of that ring. Run normally with 25 % less light, and ride through 100 ms of darkness.

**Link.** Infrared both ways, 940 nm, 115.2 kbaud, 8 mm gap, lower face. Every 10 ms: receive an 8-byte challenge, answer with 8 authenticated bytes. Our end is a full ring at 25 mm radius, bright and wide-angle; yours should be frugal. It must work at every angle.

**Known problem.** On the first prototype the power light swamped the data receiver, and mains flicker in the lamp reset the processor. The new ring is DC-driven, but the glare remains.

**Failure rule.** Any fault, brownout or firmware hang must end in silence, never in a stuck "all well".

**Open.** Processor, accelerometer, cell type and area, energy storage, link circuit. Four layers expected.
