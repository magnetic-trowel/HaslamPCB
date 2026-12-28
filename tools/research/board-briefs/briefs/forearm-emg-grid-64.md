# 64-channel amplifier that rides on a forearm electrode grid

A ribbon of 64 unamplified muscle signals picks up every arm movement, so this amplifier has to sit directly on the electrode grid. We print the 8 x 8 flexible grids ourselves, to study how motor units in one forearm muscle could drive a prosthetic hand.

The grid's tail ends in contacts we can still redraw, so choose the mating connector. It carries 64 electrodes, one reference and one body-ground. Signals run from tens of microvolts to a few millivolts, 10 to 500 Hz, from dry electrodes whose impedance may be 100 kilohm and differ widely between neighbours.

Our recording code already speaks to the Intan RHD2000 family, so use that: one RHD2164 or two RHD2132, whichever you can get reliably fanned out and assembled. We supply the chips. We record 2 kS/s on every channel and would like 4. Input noise should stay under 3.5 µV rms over the band, protection included.

The other end is a 1.5 m thin cable to a logger worn on the belt. The logger has an FPGA and uses the chips' own LVDS serial link. It sends its battery voltage down the same cable, 3.4 to 4.2 V. Please stay under 20 mA. The connector must latch and must not lever the board off the skin.

What worries me:

- **Hum.** The arm carries millivolts of mains common to all electrodes. Channels that differ in stray capacitance turn it into something that looks like muscle. The reference input is shared by every amplifier, so it loads its electrode far harder than any single channel does.
- **The link.** Its edges arrive within a couple of centimetres of the inputs.
- **The volunteer.** No single failure may drive more than 50 µA DC through any skin contact, reference and ground included. The logger is battery-only when worn.

Keep it to 35 x 35 mm, under 8 mm tall with the grid mated, and light enough to hold with tape. The skin side should have nothing sharp or warm. It gets wiped with alcohol, and hands will plug and unplug grids all day, with the static that brings.

This is for research, not diagnosis. Logger, grid and housing are ours.
