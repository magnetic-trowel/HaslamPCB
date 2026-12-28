# Front-wheel ABS driver for a cargo e-bike test rig

This is a development controller for our rig and closed test track, not a product.

**What it drives**

Our hydraulic block in the front brake line has two solenoid valves and a small return pump. Unpowered, the hold valve is open and the release valve closed, so the lever brakes as normal.

- Valves: 5 mH, 4 ohm cold and about 30 % more when hot. Each needs 1.5 A to pull in, then 0.5 A to hold, at up to 50 strokes a second.
- Pump: brushed 12 V, on/off, 1.5 A running, 6 A if you simply connect it.

I need 1.5 A in a hot valve within 1.5 ms at 10.5 V, and the current gone within half a millisecond at turn-off.

**What it reads**

Two passive two-wire coil pickups (about 1 kohm), one per wheel, each on a 100-tooth ring. At 5 km/h that gives 66 Hz and only about 30 mV peak; both grow with speed, to 50 km/h. The rear cable is 1.6 m, beside the motor wiring. Clean edges at 5 km/h matter most, because that is where lock-up is hardest to call. On our breadboard, valve turn-offs and pump brush noise showed up as extra teeth.

Plus a brake-lever switch to ground.

**Power**

Either a 3S lithium pack, plugged in live, or the bike's 12 V outlet, which folds back above 5 A. Say 9 to 15 V. Below 10.5 V it should stop intervening rather than run slow valves.

**When it goes wrong**

I care about this most. A crashed processor, shorted transistor, broken sensor wire or brown-out must leave plain hydraulic braking. No single fault may keep either valve energised for longer than half a second, regardless of firmware. Light a warning lamp (12 V, 100 mA, on the handlebar) whenever ABS is unavailable, ideally even with the board dead.

**The rest**

An STM32 suits our code. Add USB-C for setup and microSD logging of speeds, valve currents and supply at 1 kHz. It lives in a splashproof frame box, with vibration, -10 to 50 °C, and locking connectors along one side. Driver scheme and sensor front end are your call.
