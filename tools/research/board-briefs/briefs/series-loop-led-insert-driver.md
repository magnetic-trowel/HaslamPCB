# LED driver for a 6.6 A series street-lighting loop

**Job.** Heritage lampposts stay on their original constant-current loop. Replace the filament lamp in each with an LED module. This board is the driver, one per post, in the lamp head.

**Source.** 6.6 A rms, 60 Hz, from the secondary of a 45 W, 6.6/6.6 A isolation transformer. The loop regulator dims by stepping the current: 6.6, 5.2, 4.1, 3.4, 2.8 A. It uses thyristors, so the waveform is chopped at the low steps. Open secondary: up to 25 V rms, with narrow peaks measured near 80 V. Shorted secondary: up to 7.1 A, which the transformer tolerates indefinitely.

**Load.** Existing LED module on the post's heat sink, 33 to 37 V, 650 mA at full brightness.

**Requirements.**
- Input power at 6.6 A: 30 W maximum, so only about 5 V rms at the terminals. Two ordinary diode drops would waste around 9 W.
- Power factor 0.9 or better at 6.6 A. No visible flicker at any step.
- Starts unaided at any step within 2 s. Light follows loop current: full at 6.6 A, roughly 15 % at 2.8 A, monotonic between.
- LED module open, LED module shorted, or driver dead: the input goes to a short circuit and stays there. The loop and the other posts must not notice.
- The fault short must hold with no working supply on the board and carry 7.1 A for months, until someone brings a ladder.
- A fault caused by a momentary surge clears at the next evening's switch-on.

**Environment.** Closed cast head, still air, -30 to +60 °C around the board, condensation. Long buried loops pick up lightning: 6 kV, 3 kA combination-wave surges between the input terminals and from both of them to the earthed post. The secondary floats. Electronics to metalwork: 1500 V AC withstand.

**Mechanical.** Screwed to a flat aluminium tray, which can take heat. 100 x 70 mm maximum, 25 mm high. Screw terminals for 2.5 mm² on the input at one end, LED terminals at the other. The electrician connects either input wire to either terminal.

**Open.** Rectifier type, how surplus current is diverted, storage, LED converter, crowbar device, whether there is a microcontroller. Service life target 15 years of nights.
