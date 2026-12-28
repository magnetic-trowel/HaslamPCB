# Nine-millisecond ride-through card for a 48 V radio shelf

Two or three times a year somebody else's equipment fails short on the 48 V bar that feeds our radios. The shelf belongs to a volunteer network, sits in a borrowed corner of a telecom hut and runs off the hut's shared battery plant. Their fuse clears the fault in about 5 ms, but by then the bar has been at nearly zero volts, my shelf has dropped out, and the network is gone for four minutes while it boots.

I want a card that goes in line with the feed and carries the shelf through that hole. Counting the falling and rising slopes on either side of the short, I make it 9 ms at 200 W, so 1.8 J delivered. If the lights on the radios don't blink, it worked.

The obvious fix is a big capacitor across the input, and I did the sum. The feed can already be down at 43 V when the fault comes and the shelf quits not far below that, so I'd need around 11,000 µF at 100 V rating. That won't fit. I gather telecom gear manages with a much smaller bank held at a higher voltage. Whether you do that, how high, how big and how it is let into the load are yours.

What's on either side:

- **Feed in:** 43 to 57 V DC, normally about 54 V. The plant is positive earth, so the hot wire is the negative one, and the positive is bonded to the rack. About 5 m of heavy cable from the bar, on a 10 A breaker that is ours alone. Screw terminals for 4 mm² wire.
- **Shelf out:** same polarity, same terminals, 200 W constant power, so nearly 5 A at the bottom of the range and more as the voltage falls. The shelf's converters are happy from 38 to 72 V. Below that they lock out, and above 75 V they are out of ratings.
- **Alarm:** a voltage-free contact, closed when the card is charged and ready, open otherwise, including when it has no power. It goes to a 48 V alarm input drawing a few milliamps.

I can see three things going wrong. Joining a bank at, say, 80 V to a bus at 40 V through a good switch is close to a short circuit. I measured about 470 µF inside the shelf, probably half that when it gets old, and that isn't enough to soak up the step. Too eager and the shelf sees an overvoltage; too gentle and the bus falls through 38 V. With old capacitors the shelf only coasts for something like 150 µs from a 41 V trigger point.

Second, the input has to be shut off at the same moment. Otherwise my carefully stored energy goes backwards up the cable and into the neighbour's short.

Third is the end of the fault. When their fuse blows there will be a couple of hundred amps flowing in the bar's wiring, and the feed comes back with a kick on it. I've never caught that on a scope, so allow for 100 V lasting some tens of microseconds. The card has to survive that, not pass it on, and reconnect to a shelf sitting at perhaps 40 V without tripping our breaker.

People do reset the breaker onto the same fault, so I need the bank fully charged again within one second of the feed returning. A cold start from empty can take longer, but it shouldn't pull a big gulp from the plant. Radios keying up will put dips of about a volt on the feed, never taking it below 42 V at the card. Those must not set it off. If the outage outlasts the stored energy, let the shelf go down cleanly, once, rather than have it stutter.

In ordinary running the card is just a piece of wire, and I'd like it to waste less than 2 W in total being one. A dead charger or a failed bank capacitor mustn't take the shelf down with it.

It lives in a 1U tray behind the shelf with no fan: 160 x 100 mm board, nothing taller than 32 mm above it, feed terminals on one short side and shelf terminals on the other. The hut goes from -10 to 50 °C. Size the bank for cold capacitors that are ten years old. I service this alone, so I want a light that stays on while the bank holds a dangerous voltage, and the bank down below 30 V within a minute of losing power.

A push button that sets off a real dump with the feed healthy would let me test it on a visit. I don't need a processor, logging or a network port. If you want a small microcontroller, fine, but the switchover shouldn't wait on code.
