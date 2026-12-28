# Dawn chorus logger that writes a species list, not terabytes

Every spring I strap thirty recorders to trees, and every summer someone must get through 2.5 TB of audio. The new box should do the listening. For four hours a day around dawn and dusk it hears everything, names the birds on the board, and saves a line per detection plus a ten-second clip of the interesting ones to a microSD card. I visit monthly; there is no radio.

The published network I want to run takes 2.5 s of 24 kHz audio. Its weights are 7.9 MB, 8-bit, and one pass takes about 70 ms on an STM32N6 at 400 MHz. My tools target that family, so use it if the assembler can really get a package; otherwise anything that keeps up in real time within the energy below. Allow for 16 MB later.

Power is one 18650 cell (3 Ah, replaceable by me) and a 6 V, 2 W panel that spends much of the day in shade. I need ten days with no sun at all. That works out at about 150 mW average while listening and 1 mW otherwise, everything included. Nights reach -10 °C, so the cell must not be charged when it is frozen. If it runs flat, the log must survive and the box must restart when the sun returns. The clock should drift no more than five minutes in a season.

My old units ticked. Each time the processor woke, the supply jumped and the recording got a click where a distant goldcrest should have been. This design is worse on paper: a burst of memory traffic and several hundred milliamps every 2.5 seconds, next to a microphone. I want a noise floor of 26 dB(A) or better with the network running, and no trace of that rhythm in a quiet recording. Remember that parts can make sound as well as electrical noise.

The microphone listens through a membrane in the bottom wall of a sealed 120 x 80 mm box, so it sits on the board facing down. The card, a USB-C setup port and a status light are reached with the lid off. Expect condensation.

Memory, power scheme and whether something smaller does the listening are up to you.
