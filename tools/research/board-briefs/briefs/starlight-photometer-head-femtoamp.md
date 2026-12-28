# Stellar photometer head, silicon photodiode, digital output

**Need.** Replacement detector head for a school observatory. Measures one star at a time against a comparison star for variable-star work. Existing head is about 30 years old: photodiode, 50 gigohm feedback resistor. Drifts, and dislikes damp nights.

**Position.** Head body sits behind a 31.75 mm eyepiece barrel and a 1 mm field aperture, both existing. Board is round, 50 mm maximum diameter, one per body. Photodiode at the exact centre, facing the telescope. Cable leaves from the rear face. Depth available: 18 mm behind the board, 8 mm in front, up to the aperture plate. The beam is f/10 with no lens after the aperture, so the diode's window must end up close behind it.

**Signal**

- Range: 10 fA to 1 nA. Most targets sit below 100 pA.
- Noise, dark, 10 °C: 1 fA rms or better in a 1 s reading.
- Linearity: 0.2 % from 1 pA to 1 nA, including across any range change.
- Zero drift: under 2 fA in 10 minutes with ambient falling 3 °C per hour.
- Readings: back-to-back 1 s integrations with no more than 1 % dead time. Host sums them to 10 s or longer. Also a 10 per second mode, noisier, for centring the star.
- Any range change settled within 5 s.

**Detector.** Silicon photodiode, glass-window metal can, active area slightly over 1 mm across, used from 400 to 900 nm. Choose one with shunt resistance typically 100 gigohm or higher at 25 °C. Hand-fitted by us.

**Interface.** One 5 m cable carrying power and data to a small box beside the telescope, which already has a 12 V battery (11 to 14.5 V) and a computer. Any robust wired serial scheme; state what the far end needs. Telescope tube, mount motors and battery negative are already connected together through the mount, and the metal head body touches the tube. The cable must not close a loop that puts motor current through the head.

**Also report.** Temperature at the detector and humidity inside the head, once per reading, so drift can be separated from starlight. Flag overload.

**Heat.** Total dissipation in the head under 300 mW, and steady. Detector dark current rises about 12 % per °C, so a processor that wakes and sleeps shows up as a slow false signal.

**Environment.** Unheated dome, -10 to +30 °C, dew on most nights. Body is gasketed with a desiccant capsule, but gets opened. Assume the board will see 80 % humidity.

**Known problems on this kind of board**

1. Leakage. With 1 V across it, a surface path of 100 teraohm carries 10 fA, our faintest signal. Ordinary board material, flux residue, fingerprints and moisture can all be worse than that.
2. Range switching. Any switch or relay on the input dumps charge and has its own leakage. 1 pC is 100 s worth of a 10 fA star.
3. Movement. The telescope slews between readings and the cable flexes. Vibration at the input makes current.
4. The converter and data link share a 50 mm disc with the input.

**Open.** Resistor feedback or charge integration. One range or several, and how they are changed. Converter type. Processor. Shielding, within the 8 mm.

**Not included.** Filters, flip mirror, cooling, the box at the far end, host software.

**Acceptance.** Capped head logged overnight in the dome. Then a constant faint source, ten slews, same reading within the noise.
