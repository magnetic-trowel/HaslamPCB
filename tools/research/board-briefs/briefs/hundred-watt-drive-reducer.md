# 100 W in, 1 W out: drive reducer for an LDMOS amplifier

My old valve linear died and its replacement is a transistor amplifier that is fully driven by 1 W and dead at not much more. My radio makes 100 W, and overshoots towards 200 W for a few milliseconds at the start of a word. I need a board to sit in the coax between them, 1.8 to 54 MHz.

On transmit it takes off 20 dB (±1), flat within half a dB across the range, and shows the radio better than 1.2:1. After that, a hard limit: the amplifier input must never see more than 14 V peak while keyed, yet at a clean 1 W, which is already 10 V peak, the limiter's harmonics should be 50 dB down.

On receive the pad has to be out of the way, under 0.3 dB loss. The radio's key line, a contact to ground, goes through your board to the amplifier, whose key input is 12 V at up to 100 mA. RF follows by 15 ms at the earliest, and the amplifier's own relays need 5 of those. Unkeyed, the amplifier joins its input straight to the antenna. The amplifier may only be keyed once the pad is definitely in circuit. If RF turns up without the key line, the amplifier stays unkeyed. With no power on the board, the pad is in line.

The pad turns 99 W into heat. I'll bolt the board to a finned heatsink of about 0.7 °C/W, no fan, in a shack that reaches 35 °C. Typical use is 100 W for 15 seconds in every 30, all evening. Held on continuously, it will overheat, and must then unkey the amplifier and light an LED. Remember I may still be talking into it at that point.

I'll buy a flange-mount 100 W attenuator and fit it by hand, aluminium nitride, not beryllia. Allow for it expanding against the board.

Watch the bypass: with 100 V peak on one side and 10 V on the other, what sneaks across an open relay counts at 54 MHz.

Supply is 13.8 V from the station. BNC in and out at opposite ends, phono sockets for keying. Limiter, relays and sensing are your choice.
