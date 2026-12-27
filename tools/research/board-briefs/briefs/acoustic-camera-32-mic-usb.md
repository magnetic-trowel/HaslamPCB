# 32-microphone array for a build-your-own acoustic camera

Point a flat panel at a noisy machine, and a laptop paints a coloured blob over the video where the noise is coming from. That is what the students in our electronics club will build this term and show at a public demo. They write the beamforming software. I need the panel, six of them, so that every group has its own.

The panel carries 32 digital PDM MEMS microphones around a central 20 mm hole that a camera looks through. All 32 channels must reach the laptop raw, 24-bit at 48 kHz, as an ordinary multichannel USB audio device that Linux opens without a special driver. No beamforming on board. That is 37 Mbit/s of samples, so it has to be high-speed USB. The camera is a common 38 x 38 mm USB 2.0 webcam module, fixed behind the board and drawing up to 200 mA at 5 V. I'd like it plugged into the panel by its short lead, so that one USB-C cable carries both sound and picture. Everything runs from that cable, and because some of our laptops only have older ports, the total including the camera must stay under 500 mA.

**Geometry**

The board is round or nearly so, about 200 mm across, with the microphones spread over as much of it as you can use. Please avoid a regular grid, because the students would see ghost sources. A spiral or something similarly irregular is what I have in mind, with the closest neighbours around 20 mm apart. I need a table of the final microphone coordinates and channel numbers, good to 0.2 mm, since the software depends on it.

The front faces the noise and should be bare and flat: no connectors, no tall parts, nothing to reflect sound beside a port. Microphones that listen through a hole in the board suit this well. The holes have to stay open and free of flux. On the back I want four mounting holes, a tripod plate position, a power LED and one "streaming" LED that can't be seen from the front.

**What worries me**

- All microphones must sample from one common clock and start together, with channel numbers in the same order after every power-up. A constant offset of a few nanoseconds is nothing acoustically. A slow or ringing clock edge that some microphones count twice is a real problem, and this clock has to visit 32 places on a 200 mm board. Someone who tried half as many on a small board got silence from half of them.
- Microphones that share a data line take turns within each clock cycle. Typical parts need up to about 100 ns to present valid data, so at 2.4 to 3 MHz there is little time left to read it.
- Supply noise from the USB electronics or the camera would appear on every channel at once, which beamforming reads as a source straight ahead.

Students will handle these panels, so the USB connectors need static protection and firmware should be recoverable over USB, without a special programmer.

What does the capture and the USB audio is your choice: a small FPGA, a multicore audio processor, or a microcontroller if you can show it keeps up. Four layers are fine. Indoor use only, and no enclosure.
