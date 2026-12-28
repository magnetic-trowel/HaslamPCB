# VNA calibration coupon for parts on our standard 4-layer board

We measure chip capacitors and ferrites on a two-port VNA. Calibrating at the cable ends leaves the connectors in the data, so we want a passive FR-4 coupon moving the reference planes to the pads of the part, by TRL, from 100 MHz to 6 GHz. The board is JLCPCB's default 1.6 mm stack with 7628 prepreg.

It needs to carry:

- a thru, a reflect for both ports, and enough delay lines to keep the phase difference between 20 and 160 degrees from 300 MHz up
- a matched load for both ports, covering the range below that
- one 0402 series site for the part under test
- one deliberately mismatched line, to prove the calibration worked

All connectors are edge-mount SMA. TRL assumes every launch is identical, so repeatability matters more to us than a perfect 50 ohms; still, aim for lines within 5 % and launches better than 15 dB return loss at 6 GHz. Our last attempt came out near 57 ohms and had a sharp loss dip at 4.2 GHz in the longest line.

One board, 100 x 100 mm at most, to stay in the cheap price bracket. Lines of different lengths still have to end at board edges, with torque-wrench room.

Print each standard's name and electrical length on the board. Outline, line type and number of lines are yours.
