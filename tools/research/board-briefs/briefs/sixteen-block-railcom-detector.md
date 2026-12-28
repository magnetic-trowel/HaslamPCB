# Sixteen-block train detector that listens to the locomotives

I need an instrument that tells me which locomotive is standing on which piece of track, and facing which way. Our club layout runs about 60 trains from a computer. When the computer crashes, that knowledge is lost, and somebody crawls through the hidden sidings reading numbers aloud.

The physics is awkward. The track carries DCC, a square wave of up to ±18 V on which trains draw amps. After each command packet the booster shorts the rails together for under half a millisecond, and each locomotive replies with a current of about 30 mA at 250 kbit/s (RailCom). Its polarity tells us the orientation. A current above 10 mA must read as "0" and one below 6 mA as "1", in either direction. The gap opens about 30 µs after the packet ends and the receiver has to be settled by 75 µs. Locomotives in different blocks answer at the same instant, so all sixteen blocks must be received together. Our booster already makes the gap; the board only listens.

Each block needs:

- 3 A continuous, with no more than about 0.4 V lost
- at most 200 mV drop at 34 mA during the reply
- occupancy sensing down to one wheelset fitted with a 10 kΩ resistor, about 1.5 mA, without false reports from the capacitance of 10 m of track cable

One booster, limited to 8 A, feeds the whole board and takes a fraction of a second to trip when a derailment shorts a block. The board must survive that repeatedly. It should take its own power from the track feed, and keep reporting the last occupancy for ten seconds after the track goes dead.

Everything on the measuring side therefore rides on the track voltage. The computer's USB and an RS-485 layout bus, on two RJ45 sockets for daisy-chaining up to 100 m, must both be isolated from it.

My worry is the neighbour: block 7 switching 3 A beside block 8, where tens of millivolts are the message. Heat matters too, with several blocks loaded under a closed baseboard.

One LED per block, visible beside its pluggable track terminal, would spare us much crawling. How you sense, digitise and decode is entirely open.
