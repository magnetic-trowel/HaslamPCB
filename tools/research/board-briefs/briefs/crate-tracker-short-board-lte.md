# Tracker for returnable crates, with the aerial on a 60 mm board

Hired-out transport crates are supposed to come back, and plenty of ours don't. They are wood or plastic. I want a tag screwed into the recess in the bottom runner that tells me where each crate ended up, in Europe or in the States, for three years without anybody touching it.

The recess decides the size. The case is moulded plastic, 84 x 48 mm and 24 mm deep outside, and the board inside can be 60 x 40 mm and no more. Two 4 mm steel screws hold it down, one through a lug at each end, about 5 mm beyond the short ends of the board. Nothing sticks out, so the phone-network aerial and the GPS aerial both have to live on the board.

That is the hard bit, and I've been burnt by it. The last tag worked on the bench and went deaf once it was fixed to a crate. The radio lab told me the board is much too short for the lowest American channels, down at 699 MHz, where a board nearer 107 mm would be comfortable. An aerial this cramped covers only a narrow slice at a time, and our low bands run from 699 to 960 MHz. Whatever you put in its path, the tag still has to pass radio approval on harmonics. The battery is a lump of metal in the same small space.

What I need from it:

- LTE-M on bands 2, 4, 5, 12 and 13 for the US, and 3, 8 and 20 for Europe. Same board for both, chosen by software.
- At least 10 % total aerial efficiency on the low bands and 30 % on the high ones, measured in the case with the battery fitted.
- No more than 3 dB worse when screwed to damp pine or to plastic than when held in free air.
- A position within about 10 m under open sky. Slow is fine; it can take a minute.

A crate moves about three times a week. The tag should notice it being picked up, wait until it has sat still for a while, get a position, send one short message and go back to sleep. Asleep, the whole board should take less than 10 microamps from the battery, motion sensing included.

Power is one CR123A lithium cell, not rechargeable. New it gives 3 V, but cold and half used it sags hard when the radio shouts at 23 dBm, and the radio must still get what it needs then. Crates stand outside from -20 to 55 °C. I'd rather lose a message than have the tag lock up and flatten its cell retrying.

The man who writes our software knows Nordic's nRF91 parts, so use the nRF9151 module. The SIM should be a soldered one. He needs a way to program the board, which can be bare pads, and the lab needs to get a cable onto the cellular feed in place of the aerial, and to retune it by changing small parts once the case is moulded.

Which aerials, where they and the battery go, and how the supply is arranged are yours to decide. Four layers is fine. I'd sooner hear that a number can't be met than find out in a yard in Ohio.
