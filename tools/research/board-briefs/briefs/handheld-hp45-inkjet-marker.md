# Controller for hand-swiped carton marker, HP45 cartridge

**Need:** handheld printer for a packing bench. Pull the trigger, wipe it across a carton, plank or sandbag, and it prints a date, logo or barcode 12.7 mm tall. Our old controller used a processor module that is no longer sold; use one we can buy as a chip or radio module.

**Cartridge**
- HP45 / 51645A type, 300 nozzles, 600 dpi. 52 contacts: 22 address lines, 14 heater supply lines ("primitives"), 14 grounds, a 300 ohm reference and a temperature resistor that reads about 10 ohm above it at 20 °C.
- Mates through a Molex 52180-series spring connector, about 19 x 33 mm, contacts roughly 2 mm apart. We supply and fit it.
- Each heater is about 30 ohm and fires from 9 to 12 V for 2 µs. Address lines only drive gates, but need 12 V.
- One address is open at a time, so up to 14 heaters fire together: 5.6 A.
- Sequence per address: open, wait 2 µs, fire 2 µs, wait 3 µs, close. All 22 take 154 µs.

**Print**
- 600 dpi up to 110 mm/s, 300 dpi up to 220 mm/s, stepped by a quadrature encoder wheel (5 V, cable 150 mm). Print follows the wheel in both directions.
- Images arrive over USB-C or Bluetooth LE and stay stored with power off.
- Darkness must not depend on content. Heater energy may vary no more than 10 % between one nozzle firing and all 14.
- Heater voltage set by firmware, to suit each cartridge and its temperature.

**Protecting the head**
- A heater held on much beyond 2 µs is dead. The limit must hold with firmware crashed, in reset, being flashed or never loaded: no heater on longer than 3 µs.
- An address that closes before its heater supply destroys the transistor inside the head. Brown-out and battery removal included.
- Head power off until a cartridge is detected and its temperature reads sensibly. Off again above 70 °C.
- Per-nozzle electrical test on demand, at a level that does not eject ink or heat a dry nozzle.

**Power**
- Two 18650 cells in series, 6.0 to 8.4 V, 3 Ah, removable holder in the grip. Reversed cells must do no damage.
- Solid black at full speed is about 7.5 W into the heaters. Real jobs run near 15 % coverage. Target: an 8 hour shift, printing a quarter of the time, electronics always awake.
- Charge from any 5 V USB-C source while idle. No printing from USB power alone.

**Mechanical**
- Board stands upright behind the cartridge, with its contact connector on the face towards the ink. Nothing else on that face may stand taller than the connector body within the cartridge outline, 19 mm wide and 92 mm tall.
- Width limit 60 mm, set by the grip. Encoder and trigger leave at the bottom, USB at the top, battery on the rear face.
- Ink will leak onto the connector. It conducts: a wet contact field must not fire a nozzle or damage the board.

**Watch:** the current steps are amps in well under a microsecond, a few centimetres from the temperature reading, which moves only about 1.1 ohm per °C, and from the encoder edges.

**Open:** processor, driver type, how the time limit is enforced, supply and charger topology, layer count. **Out of scope:** colour, multiple heads, ink level.
