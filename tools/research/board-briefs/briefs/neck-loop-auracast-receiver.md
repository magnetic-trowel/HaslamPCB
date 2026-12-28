# Neck-loop pendant: Auracast audio for telecoil hearing aids

Many hearing aids have a telecoil but no Bluetooth audio. This pendant receives an Auracast broadcast, in a theatre or from a TV, and drives its neck cord as a magnetic loop the aid hears directly.

Requirements:

- Firmware is on the nRF5340; a phone app picks the broadcast. Reception to 20 m with the pendant on the chest. In a case this small, the cord is never far from the antenna.
- Mono, 100 Hz to 5 kHz, flat within 3 dB in the magnetic field.
- The field at the ear needs about 0.7 ampere-turn peak round a 75 cm cord; speech averages roughly a quarter of that. We make the cord, so tell us the turns you want.
- The cord has a breakaway clasp. Opening mid-programme must do no harm.
- 10 hours from our 400 mAh lithium pouch cell. USB-C charging, never while worn.
- Volume up, volume down, one power/pair button, one LED. Under 40 g complete, board no larger than 50 x 32 mm.

The trap is buzz. The radio wakes for every 10 ms audio frame, so battery current pulses at 100 Hz and its harmonics, right in the speech band. Anything that reaches the cord is heard exactly like programme. With silence playing, everything in the cord between 100 Hz and 5 kHz must stay 50 dB below peak level, down to an almost empty cell.
