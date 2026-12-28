# Silent antenna changeover for a 1.5 kW HF amplifier

Morse operators with big amplifiers all want rid of the same thing: the relay. They want to hear the band between their own dots while running full power, and a relay clacking away beside the key is no good to anyone. I need a board that does the changeover with PIN diodes, goes in its own metal box beside the amplifier, and does not come back to me with a hole burnt in it.

Four coax connections: the transceiver, the amplifier's input, the amplifier's output, and the antenna. All 50 ohm.

- Receiving: transceiver straight through to antenna, the amplifier cut off from both.
- Sending: transceiver to amplifier input (up to 100 W), amplifier output to antenna (up to 1,500 W).

It has to cover 1.8 to 30 MHz without tuning or band switching. The bottom end is the hard one for these diodes, so don't design it for 14 MHz and hope.

**What the antenna side sees.** 1,500 W into a good antenna is 387 V peak and 5.5 A RMS. My customers' antennas are not all good. Allow for 2:1 SWR at full power, all day, which works out near 550 V peak and 7.8 A RMS at the worst spots. If a feeder falls off altogether, the peak heads for 775 V until the amplifier trips. Say 20 ms. I want it to survive that. People also hold the key down for a couple of minutes while tuning, and some run teletype for five, so rate it for continuous carrier, not for Morse.

**Losses.** I'd like less than 10 W of heat in the sending path with a matched antenna at full power. Receiving, half a dB of loss at most. With the amplifier running, no more than about 15 mW of its output should find its way back to the transceiver socket through the receive side, which is 50 dB of separation, at 30 MHz as well as at the bottom.

**Speed and order.** This matters more than anything else. A diode caught half on with power running through it turns into a heater and is gone before you smell it. So:

1. The transceiver pulls its key line to ground (up to 5 V on it, a few mA).
2. The board swaps the diodes over and checks for itself that they really have swapped, on both sides.
3. Only then does it key the amplifier (closing a line to ground, up to 24 V and 100 mA) and give the transceiver its "go ahead" signal, another closure to ground.

I want that done within 1 ms. Going back to receive, wait until the RF has actually stopped, since plenty of rigs let the last bit of the dot trail out after they've let go of the key line, then take no more than 1 ms again.

Not every rig has a go-ahead input, and cables get left off. If RF turns up when the board wasn't told to send, it must keep the amplifier locked out, light a red lamp and stay in the receive position with the transceiver's 100 W going through it. It mustn't try to change over under power. This protection should work without any software.

**Supply.** 13.8 V from the station supply, really 11 to 15 V, 3 A at most. Holding the sending diodes on takes real current, somewhere around an amp by most designs, and holding diodes off against that RF takes several hundred volts. Make the high voltage on the board. After switch-off it should be down below 50 V within five seconds, because I will have my fingers in there.

Two things to think hard about. First, that high voltage maker is sitting an inch from a receiver that can hear a tenth of a microvolt. The operator will hear any whistle from it, on any band, in every gap between dots. Second, the bias has to be fed into a line that is live with 1,500 W of RF. Whatever feeds it will see that full voltage across the whole frequency range, and anything that gets past will upset the driver or the logic.

With the power off I'd like the transceiver connected directly to the antenna, so a dead box doesn't take the station off the air. An ordinary relay is all right for that as long as it only clicks when the box is switched on or off.

The box is die-cast aluminium, about 240 x 160 mm inside. The base can be used to get rid of heat, and I'd sooner do without a fan. Coax sockets go along the back, lamps and the 13.8 V switch at the front. Shacks run from 5 to 40 °C. Long wires pick up static, so give the antenna somewhere to drain it.

Proper high-voltage PIN diodes come from the RF distributors. I'll buy them and solder them in myself if the assembly house can't. How many, in what arrangement and at what bias is up to you.
