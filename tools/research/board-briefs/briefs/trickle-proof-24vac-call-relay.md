# Two-channel isolation relay that ignores thermostat trickle current

Technicians fit this between a power-stealing thermostat and a touchy boiler input. Ordinary relays fail there: trickle current holds the coil in after the call ends, and brief recharge closures click the boiler.

The thermostat's 24 VAC transformer (20 to 30 V, 50/60 Hz) lands on R and C and powers the board. Two call wires come back. Each closes one normally open dry contact, isolated from the thermostat side and the other contact; the loads may have separate transformers. A contact may switch a 1 A, 24 VAC contactor coil or a 5 V logic input drawing 1 mA.

Each call input:

- Idle, the thermostat steals up to 15 mA through us; the input must stay under 6 V.
- Calling, its switch needs at least 25 mA to stay latched.
- 17 V is a call; 8 V is not.
- Full-voltage closures up to 2 s are recharge pulses. Pull in after 3 to 5 s of steady call, release within 2 s, never chatter.

A bleed resistor that satisfies the first line burns over 2 W a channel at 30 V. The box is sealed plastic in a 40 °C boiler room, so hold the board under 3 W with both channels calling.

No microcontroller. One lamp per channel shows contact state. Screw terminals for 18 AWG solid wire; 85 x 45 mm maximum to fit.
