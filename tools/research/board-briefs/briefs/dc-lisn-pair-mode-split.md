# Two-line 5 µH LISN with common-mode and differential-mode outputs

Conducted noise from our small DC-powered instruments keeps turning up for the first time at the test house. I would like a line impedance stabilisation network for our own bench that also tells me which kind of noise I have.

The supply enters on two heavy terminals and leaves to the equipment under test on two more. Both conductors, positive and return, get their own 5 µH, 50 ohm network of the CISPR 25 type. It must carry 20 A continuously at up to 60 V DC, dropping no more than 0.35 V per line. I expect the main inductors to be air-cored, and I am happy to wind and solder them if you specify them.

What I need to measure:

- The noise on either line, at 50 ohm.
- The sum and the difference of the two, at 50 ohm, with a fixed and stated scale factor.

I have one spectrum analyser and look at one output at a time. Whichever I use, both networks must still see their proper 50 ohm load.

The impedance presented to the equipment should stay within 20 % of the standard curve from 150 kHz to 108 MHz. The measuring path should be flat within 1 dB over that range. For the mode split, I would like at least 30 dB of rejection of the unwanted mode up to 30 MHz, and 20 dB above.

The schematic looks simple. A colleague's compact version, made from a string of small inductors, was out of limits below 200 kHz and again above 30 MHz. Pairs built in one box also tend to talk to each other through the coils' magnetic fields, and any leakage from one line to the other appears directly as a false mode.

The analyser input is delicate. Someone will connect a live 60 V supply or short the equipment terminals, and the resulting step must not harm it. The protection must not generate harmonics of its own at ordinary noise levels, up to about 100 dBµV. Stored charge should be gone a few seconds after the supply is removed.

The assembly will be bolted into a metal enclosure. Propose the size. It should need no power of its own.
