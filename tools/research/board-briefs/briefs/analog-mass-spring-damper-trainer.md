# Electronic mass, spring and damper for a control teaching lab

Twelve of these go into a university control lab, replacing a cart-and-spring rig whose bearings wear and whose friction differs every term. Students connect their own controller and treat the box as the plant.

The equation is mass x acceleration = force - damping x velocity - stiffness x position - dry friction opposing the motion. The box must solve it continuously, with analogue circuitry. Nothing sampled may sit in the signal path; the course is about continuous systems and students probe the insides.

Interfaces, fixed by existing bench gear:

- Force input: BNC, ±10 V, 1 V per newton. Load the source with 100 kilohm or more.
- Position output: BNC, 1 V per 10 mm, ±10 V.
- Velocity output: BNC, 1 V per 0.1 m/s, ±10 V.
- Settings output: 9-way D-sub socket, every knob position as 0 to 10 V for the data acquisition card. Pin order is yours.
- Power: a 24 V DC, 1 A plug-in supply. Its negative is often earthed, as are the BNC shells.

Outputs drive 5 m of coax into 10 kilohm. Students will short them, join two outputs, and put 15 V on any BNC with the box switched off. It must survive that indefinitely.

Panel dials:

| Knob | Range |
|---|---|
| Mass | 0.5 to 5 kg |
| Stiffness | 100 to 1000 N/m |
| Viscous damping | 0 to 50 N·s/m |
| Dry friction | 0 to 2 N |
| Dead zone, push side and pull side separately | 0 to 3 N each |

The dead zone blocks incoming force below its threshold and passes only the excess. The natural frequency runs from 0.7 to 7 Hz. Dials should be linear and agree with the measured response within 3 % of full scale, with no interaction: mass must not alter static deflection.

Two behaviours decide whether instructors accept it.

First, with damping and friction at zero it should ring like a good spring: a leftover damping ratio below 0.005, and it must never build up an oscillation on its own at any dial setting.

Second, dry friction has to stick. Push with half the friction force and the mass should stay put, creeping at less than 1 mm/s, only 10 mV on the velocity output. Friction flips direction exactly where velocity crosses zero, so any offset or noise there makes the mass crawl or buzz. Buzz visible on a scope at the velocity output, above about 20 mV, is a failure.

With friction at zero and no force, position should read within 20 mV of zero after ten minutes' warm-up, from 15 to 30 °C, without retrimming during the term.

Some settings will drive position or velocity past full scale. Show that on an overload light and recover cleanly afterwards. A panel switch holds the mass at +50 mm, at rest, and lets go when flipped back, for free-response experiments.

The board mounts directly behind a 220 x 130 mm aluminium panel, with knobs and BNCs coming through it, and at most 45 mm deep. Provide labelled test points for acceleration and for spring, damping and friction forces. Parts a student is likely to destroy should be socketed or through-hole.

Topology, internal scaling, rails and how a knob sets a coefficient are open. No display or USB.
