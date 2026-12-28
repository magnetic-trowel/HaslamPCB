# Ballast governor for a 2.2 kW village water turbine

The generator in our next village hydro scheme is an ordinary three-phase induction motor run backwards by a small turbine. A capacitor bank keeps it magnetised, and it is wired to give single-phase 230 V to about thirty homes. It makes 2.2 kW at best. There is no governor on the water. The board must burn whatever the homes don't take in a water heater, so the machine always sees the same load.

If the total load is too light, the turbine speeds up and the voltage climbs until lamps and radios die. If it is too heavy, the generator loses its magnetism and stops within moments. I want 230 V held within 6 %, and back inside that within two or three cycles of a 1 kW load coming or going. Frequency can float between 48 and 54 Hz.

The heater is a 3 kW, 230 V immersion element about 10 m of cable away, with its thermostat removed. How you control it is up to you, but avoid anything that makes the ballast look strongly inductive to the generator, because that steals from the capacitors. The homes listen to AM radio, so switching noise matters.

The board is powered by the generator itself, with no battery. When water is first let in, the voltage builds from almost nothing over some seconds, and any load during that time can stop it building at all. So the board should stay out of the way, wake up by about 120 V, take control, and only then connect the homes.

The board also controls:

- a contactor feeding the homes, 230 V coil, open when unpowered;
- a breaker in the capacitor circuit with a 230 V shunt-trip coil. One pulse stops generation until someone walks up and resets it. The turbine can run away unloaded without harm.

The ballast is what keeps people's houses safe. A burnt-out element, a broken heater cable or a dead power switch all mean the voltage runs away. The homes must be off within 100 ms of the voltage passing 265 V, and the breaker tripped if it hasn't come back a second later. That protection must not depend on the normal control loop or on any software. The board itself should survive 400 V AC for an hour. If overload pulls the voltage below 190 V for a second, drop the homes and try again a minute later.

I worry about the voltage measurement: the heater current is chopped out of the same two wires you are measuring, the generator is a soft source, and the waveform will not be a clean sine.

It lives in a steel box in a shed by the stream: 0 to 40 °C, wet air, ants and geckos, and lightning on 600 m of overhead line. Neutral is earthed at the shed. No fan, please. The hot parts can bolt to a large finned plate that forms the back of the box.

The nearest engineer is a day away, but there is a trained operator with a multimeter and a soldering iron. Big parts that can be changed by hand, screw terminals for 4 mm² wire, and lamps that say "running", "ballast fault" and "overload" matter more than a data link. Anything the operator adjusts must be safe to touch while the board is live. Two layers would keep spares cheap.
