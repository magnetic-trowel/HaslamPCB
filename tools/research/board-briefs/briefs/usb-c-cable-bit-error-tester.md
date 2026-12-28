# USB-C cable tester that counts bit errors

Hi,

Here is the cable tester we talked about. Our repair café has a drawer of USB-C cables, and the little LED testers pass nearly all of them because every wire is connected. Several still drop a 5 Gbit/s drive back to USB 2. I want a desktop box where a volunteer plugs in both ends of a cable, waits half a minute and gets a real answer.

## What it tests

- **Signal quality.** Send pseudo-random data at 5 Gbit/s through all four SuperSpeed pairs at once, from one receptacle to the other, and count errors on each pair. A quick check is 3 x 10^10 bits per pair, about six seconds; a long one runs ten minutes. Then spend a second each at lower drive, from the normal 1 V peak-to-peak differential down to about a quarter of that in 1 to 2 dB steps, to show the cable's margin.
- **Resistance.** VBUS and ground separately, end to end, 0 to 500 mΩ, good to 3 mΩ. A 5 A cable is only allowed 100 mΩ in VBUS and 50 mΩ in ground, including its mated contacts, so our own wiring must not be in the number.
- **E-marker.** Power the marker chip and read what the cable claims about itself.
- **The rest.** Continuity and shorts on the USB 2 pair, CC and the sideband wires.

Either plug can go in either way up, and the box should work out which way that was. Passive C-to-C cables only. If the marker says the cable is active, just say so and skip the data test.

## What it connects to

Besides the two receptacles under test: a 12 V, 2 A supply on a barrel jack, a small SPI display on a header, a start button, and a USB port for logging results to a PC. Please make that port a USB-B so nobody plugs the wrong cable into it.

## The awkward parts

The worst passive cable that still meets the 5 Gbit/s rules loses about 7 dB at 2.5 GHz. If the tester loses several dB itself we will be grading our own board, so I would like everything between the transceivers and the cable, both receptacles included, to stay under 2 dB. With a good 30 cm cable it should run error-free at the lowest drive.

Both ends of the cable land on the same board. That means our ground, and the receptacle shells, sit in parallel with the very ground wire we want to measure. You need a way round that which leaves the 5 Gbit/s return path intact.

People will plug in damaged cables with VBUS shorted to anything, and they will do it with a static charge on them. The tester should survive that and report the fault. Any protection on the fast pairs counts against the loss figure.

## Choices

I expect this takes an FPGA with four transceivers rated for 5 Gbit/s or more. I don't mind which, but it must be one you can actually get from the assembler's stock today; the obvious low-cost one was at zero when I looked. A separate microcontroller for the slow jobs is fine.

The two receptacles should face the front, far enough apart for bulky plugs. Bench use at room temperature, no battery. I expect four or six layers, whatever the FPGA package honestly needs. Faster modes and charging tests can wait.

Thanks!
