# Wireless pen oscilloscope, because mine is no longer made

For years a marker-sized scope clipped onto the wiring of my mobile robots and sent the waveform to my tablet while they drove around. The maker is gone and mine has died. I want to replace it.

One channel, 20 MHz bandwidth, 100 MS/s, 8 bits. Ranges from 20 mV to 10 V per division, eight divisions high, 1 megohm input, DC or AC coupling. The tip end is an SMA socket, since my needle tips and clip leads screw onto that. A short ground lead leaves beside it.

Bluetooth can't carry 100 MS/s, so capture 10,000 points on board, trigger there (edge, level, pre-trigger), and send finished frames. Three a second at full depth is enough. I'm writing the app, and I know Nordic's BLE chips.

I want it wireless so it can float. I clip its ground to the phase of a 48 V motor bridge, which jumps 48 V in about 20 ns, and look at the high-side gate. Every picofarad from the board to my hand or the chassis then carries current at each edge, about 2.4 mA per pF, and that current mustn't turn up as a fake signal. With the tip shorted to its own ground lead in that spot, I'd like to see less than half a division on the 1 V range. On the bench, the 20 mV range should show under 1 mV rms of noise, including while the radio is transmitting and the battery converter is running.

Power is one lithium cell of about 600 mAh, charged from USB-C. I want two hours of continuous capture, and a month on the shelf shouldn't flatten it. An LED shows charge level. When USB is plugged in, the ground clip becomes the charger's ground, so charging and measuring at the same time must be impossible.

It all goes in a plastic tube: board at most 120 x 20 mm, SMA at one end, USB at the other, one button. My fist will be around the middle, so mind the antenna.

It's for circuits under 60 V, never mains, and 60 V on the tip mustn't kill it on any range.
