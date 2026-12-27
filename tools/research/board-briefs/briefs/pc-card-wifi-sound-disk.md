# One PC Card to replace three failing parts in 1990s laptops

Fourteen portables from 1992 to 1998 are out on the floor of our computing museum for visitors to use, seven hours a day. What fails is the sound, the hard disk and the odd network dongle, and each failure means a dark exhibit until somebody finds a spare. Most of these laptops have one usable 16-bit PC Card slot, so I want one card that covers all three jobs and that I can keep on a shelf.

In the slot it should look like:

- an NE2000-style network card, carried over 2.4 GHz Wi-Fi with modern encryption handled on the card;
- an ATA disk, held as an image on a microSD card;
- a sound device with stereo output to headphones or small powered speakers.

The slot side is the standard 68-contact, 5 V, 16-bit interface, memory and I/O. No CardBus. There is one interrupt line for all three functions and no DMA; how the firmware copes with that is our problem, not yours. The bus timing is yours: on an I/O read the host expects valid data about 100 ns after its strobe unless the card has already asked it to wait. Our firmware targets the RP2350 family, so keep that. Whether it needs programmable logic beside it is up to you. Either way, show me that the pins add up once Wi-Fi, storage and sound are on it too.

**Power.** Only the slot's 5 V, give or take 5 %. The laptops are old and their batteries older. I'd like the average under 300 mA with Wi-Fi connected, and the laptop should never see much more than half an amp, even when a transmit burst lands on a microSD write. Staff will plug it in with the laptop running, and that must not brown out the host.

**Mechanics.** The board has to fit a standard Type II card, 5 mm thick over its metal lids, so it will be thin, with parts on both faces. Work to the published card outline; I'll find a frame and lids to suit your board. Pick a card-side connector that can still be bought and I'll solder it by hand; failing that, I have a box of dead modem cards to take them from. The card may continue up to 25 mm past the slot, and that part may be 10 mm thick under a plastic cover that we'll print. The 3.5 mm jack, microSD slot, a USB-C port for updates and a status LED all go there. So does the antenna, because inside the slot it would be sealed in metal. Use a pre-certified radio module.

**Failures I have seen on other cards**

- The laptop checks the slot soon after power-up, finds a card still booting, and marks the slot empty. Ours must say "busy" from the start until its firmware is ready.
- 5 V bus signals reach a 3.3 V chip whose own supply is not up yet. It works for a month, then it doesn't.
- Headphones buzz whenever Wi-Fi transmits. Here the jack and radio are millimetres apart. Visitors should not hear it in quiet passages; otherwise the sound need only be decent.

If USB is connected while the card sits in a laptop, neither supply may feed the other. The first build is 20 cards. I'd rather pay for more layers than have a marginal one.
