# Calibrated 1420 MHz front end for our 2.3 m hydrogen-line dish

A 2.3 m mesh dish is going up on the physics building roof to map neutral hydrogen in the Milky Way. Our student society has the dish, rotator and SDR receiver done. The missing piece is the amplifier at the feed, and I need boards in hand before the roof access window in ten weeks. We can afford five assembled boards at about 60 euros each, so one respin at most.

Last year's team used a hobby hydrogen-line amplifier. It saw the galaxy, but the baseline wandered all night with the air temperature, so nobody could say how many kelvin anything was. This time the front end has to calibrate itself. On command it should connect the first amplifier to either the sky or an on-board 50 ohm load whose temperature we know, and in either position add a small repeatable step of noise, around 100 K referred to the input.

Requirements we have worked out:

- About 40 dB of gain from 1400 to 1427 MHz, flat within 1 dB.
- Receiver noise below 75 K at the antenna connector, with the switch and noise injection included. Each 0.1 dB lost ahead of the first transistor costs about 7 K, and the calibration hardware has to sit exactly there. The strongest hydrogen clouds are only about 100 K.
- After calibration, readings of a steady source repeat within 1 K through a night in which the air changes by 15 °C.
- The load's physical temperature known to 0.2 K, and the first amplifier's temperature logged. Amplifiers like this drift around 0.01 dB per degree. Averaging 1 MHz for one second should resolve 0.1 %, so we would see even that.
- The noise step holds within 0.3 % overnight, after any correction from logged temperatures. Its absolute value doesn't matter; we'll measure it against absorber and cold sky.

We are in a city. There are phone masts on the next roof, strong around 900 and 1800 MHz, plus GNSS and Iridium just above our band. The amplifier must stay linear with -30 dBm from a mast at its input, and what comes out should be mostly our band. Where the filtering goes is your trade, because filter loss in the wrong place costs us kelvins.

The antenna input is SMA, bolted directly to the feed probe. The output is SMA into 15 m of coax to the SDR indoors, with about 5 dB of loss. A separate 15 m outdoor Cat5e cable brings 12 V on two pairs (we can spare 0.7 A at the source) and RS-485 on a third. The control PC selects the state and reads back temperatures. States last between 0.1 and 10 seconds, and a change should settle within 10 ms. A small microcontroller is fine, but its clock and any switching supply sit in the same box as 40 dB of gain, and we don't want to discover their harmonics at 1420 MHz.

The box is a sealed die-cast one with 110 x 60 mm available inside. Input goes on one short end, output and cable on the other. It hangs at the focus in full sun, frost and rain, -15 to 45 °C outside. Heating the sensitive part to a constant temperature or just measuring it well are both acceptable if the 1 K holds within the power budget.

The SDR and all processing are ours.
