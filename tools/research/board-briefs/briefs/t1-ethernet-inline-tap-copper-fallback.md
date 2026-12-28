# Inline tap for 100BASE-T1 car Ethernet

My automotive Ethernet tap has died, the maker no longer sells it, and current ones cost more than the car I'm fixing. I'd like to build a replacement for one link.

It goes in the single twisted pair between two control units. Each side gets its own 100BASE-T1 port, and frames pass through in both directions, damaged ones included. Every frame is also copied, with its direction, error status and a timestamp, to a laptop on an ordinary gigabit RJ45. Both directions flat out with minimum-size frames, plus your header, must fit without drops. The laptop must never be able to send anything into the car.

Added delay should be under 3 µs, whatever the frame length. Timestamps need 10 ns steps, and I want to compare the two directions to within 100 ns.

When the old one lost power, the car lost the link. When mine is off, unprogrammed or crashed, the two pairs should be joined straight through as copper within 20 ms, and the control units can then retrain by themselves. That bypass sits on a 100 ohm pair running 66.7 Mbaud both ways at once, so whatever does the switching must not spoil the match or balance in either position.

Each T1 link has one leader and one follower, and I won't always know which control unit is which. Let me set it with a switch, no laptop needed, and show link state on LEDs.

Power comes from the car's 12 V: 9 to 16 V normally, 6 V while cranking (keep forwarding), 24 V from a jump start, load dump clamped at 35 V, and someone will reverse it. I expect 3 to 4 W. It all shares a small metal box, and supply noise that gets out on the T1 pairs ends up in the car radio.

I assume an FPGA does the forwarding. Pick one I can buy, and check stock on the T1 transceivers before settling, because several are nearly unobtainable. I need a way to load it and recover from a bad image. T1 connectors are your choice; I'll make adapter leads. Put them at one end, with the RJ45 and power at the other. Expect -20 to 60 °C.
