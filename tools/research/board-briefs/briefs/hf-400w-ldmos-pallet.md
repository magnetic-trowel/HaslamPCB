# 400 W amplifier pallet for the HF bands and 6 metres

Three pairs of transistors have died in my kit-built ham amplifiers, and I want a pallet that lives. RF deck only: low-pass filters, antenna relay and control box already exist.

It uses one MRF300AN and one MRF300BN, the mirror-image pair, in push-pull. I have a drawer of them, so stay with that part. I'll fit them, and wind whatever transformers and chokes you specify, by hand.

The job:

- 1 W in (2 W is fine on 6 metres), 400 W out, 1.8 to 54 MHz, 50 ohm both ends, SSB and morse
- 48 V supply, about 15 A at full output, on screw or bolted terminals
- clean at 400 W; I don't care that it could be pushed to 600
- coax connections for input and output at opposite ends

At 400 W the last one ran 56 % efficient, so over 300 W goes into the heatsink from two small tabs. The tabs are the source terminals. I hold the key down for up to a minute when tuning. The transistor cases must stay under 85 °C, and the board has to bolt down flat on a fan-cooled 200 x 120 mm sink with nothing underneath in the way.

What killed the others: switching on the 48 V put a pulse on the gates, well past the 10 V they stand. One pair died with the two halves pulling unevenly. One went when my radio gave a 5 W burst. None of those three should hurt this board. It also mustn't take off on its own at VHF with a poor load.

Each transistor needs its own idle current adjustment, around 0.9 A, that can't be turned far enough to do damage. Idle has to hold steady as the sink warms up. Grounding the transmit line from my radio turns bias on; otherwise it's off, including with that wire unplugged.

On a small header, bring out heatsink temperature, supply current and drive level as 0 to 5 V signals for my control box. There's no 12 V on the deck, so make what you need from the 48.
