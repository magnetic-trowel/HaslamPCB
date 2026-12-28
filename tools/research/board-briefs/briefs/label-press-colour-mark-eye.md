# Replacement mark reader for an old label press

On a 1980s narrow-web flexo press, a little optical head watches for a printed mark on the web, and the die cutter fires off it. The original is dead, and the one the shop bought loses pale marks and false-triggers on glossy film. I need the board for a new head.

The web runs at up to 2 m/s over a roller, 10 mm from the lens. The light spot is 1 mm along the web by 4 mm across, and marks are at least 3 mm long. On a strong mark the cut must repeat within 0.05 mm, so 25 µs of total timing scatter at full speed. Pale marks can have three times that. A fixed delay under 50 µs is fine; the operator dials it out.

Light it with red, green and blue LEDs. Yellow on white nearly vanishes under red but shows in blue, so the head must pick the best colour itself. The operator presses a button with the mark under the spot, again on bare web, and gets a clear yes or no. A usable pale mark may reflect only a tenth less than what surrounds it. The setting survives power-off.

Trouble I already know about:

- The LEDs take a few hundred milliamps in short pulses, centimetres from a photodiode giving microamps or less.
- Some of the shop lights flicker at tens of kilohertz.
- Film throws a glare back that can swamp the receiver.

The connector is a male 4-pin M12, wired like the bought one: 1 is 24 V (18 to 30 V, under 100 mA plus the load), 2 remote teach (24 V to teach), 3 is 0 V, 4 the output. That is push-pull, 100 mA, high on a mark, and must live through a short to either rail or a miswired plug. The 10 m cable shares a tray with the motor drive's cables.

The closed aluminium head takes a board up to 60 x 32 mm. LEDs and photodiode go at one end facing the lens, the M12 at the other, with the button and two lights on the back.

Lens and housing are mine. Sampling scheme and processor are yours.
