# Eight-element 10.5 GHz receive array for a beam-steering lab

Students believe in phased arrays once they have watched a lobe swing across a plot. This board is for that afternoon: it stands on a tripod in an ordinary teaching lab, a cheap 10.525 GHz motion-sensor module acts as the target two to four metres away, and a laptop steers. Receive only.

The antenna is part of the board: a line of eight printed elements, 14 mm apart, which is half a wavelength at the top of the band. Each element has its own phase and gain control, in steps of 6 degrees and 0.5 dB or finer. Elements 1 to 4 sum into one channel and 5 to 8 into another. Both are mixed down with a common on-board local oscillator to an IF near 2.2 GHz and leave on two SMAs for a two-channel SDR. Separate halves let us teach monopulse in the same session.

It must work from 10.4 to 10.65 GHz. Those motion modules wander, and some land anywhere from 10.1 to 10.7, so more bandwidth is welcome if the antenna can honestly give it. I would like a clean main lobe, about 13 degrees wide at broadside before tapering, steerable to 45 degrees either side, with first sidelobes 25 dB down once a gain taper is applied.

Signal strength is not the problem. At three metres each element collects something like -45 dBm, so don't spend money chasing noise figure. Phase is the problem. One millimetre of board line at this frequency is around 20 degrees, and any error that grows along the row points the beam somewhere else. Fixed offsets can be calibrated and stored on the board; offsets that move as the board warms up, or with steering because the channels couple, cannot. After calibration I want channels within 5 degrees and 0.5 dB of each other.

Some other things that will bite:

- We buy from a low-cost board house that offers multilayer FR-4 or two-layer Rogers/PTFE, and no hybrid of the two. FR-4 permittivity varies enough between lots to shift a narrow patch by its whole bandwidth; two layers leave very little room behind the antenna. Choose, and tell me why.
- The active parts dissipate 3 to 4 W, and the metal that carries heat away is the same metal the antenna needs behind it unbroken.
- The room is full of 2.4 GHz Wi-Fi and the IF is right next door.
- Local-oscillator spurs should not be mistaken for targets. Phase noise of -90 dBc/Hz at 10 kHz offset is plenty.

Power and control share one USB-C connector, 5 V at up to 3 A. A small microcontroller appears as a serial port, holds a table of at least 121 beams plus the calibration, and steps through 100 beams a second with all eight channels changing together. A 3.3 V trigger output marks each step so the SDR recording can be lined up.

Use four-channel X-band beamformer chips that can be bought in single quantities. I expect to purchase them myself and send them to the assembler, so its stock need not limit you there.

The front face is antenna only, nothing tall and no connectors. Put cables on the bottom edge or the rear, with tripod-plate mounting holes. Element shape, polarisation (mark it on the board), LO frequency and side, filtering and the rail arrangement are yours. Transmit, radar ramps and the SDR itself are out of scope.
