# Palm-size transverter for the 5760 MHz amateur band

For hilltop contests on 5.7 GHz I already own a 432 MHz all-mode radio, a small dish and a 10 MHz GPS-disciplined reference. What's missing is the box between them: it takes 432 MHz from the radio and puts it on 5760 MHz, and the other way round on receive. Mostly SSB and Morse, plus the weak digital modes. Commercial modules cost more than the rest of my station, so I'd like a printed ring mixer and printed filters wherever that makes sense.

I could use my 144 MHz radio instead, but I think that would be a mistake. The image would be only 288 MHz away, and on transmit the oscillator would sit 144 MHz from the signal I want, right on the filter skirt. With 432 the oscillator is at 5328 MHz and the image at 4896 MHz, which printed filters might manage. So 432 it is.

What I'm hoping for:

- About 100 mW out at the antenna connector, clean enough for SSB, so with some headroom above that.
- Receive noise figure under 4 dB at the same connector, including whatever switches the antenna.
- Oscillator leakage, image and other rubbish at least 50 dB down on transmit, and image rejection of 40 dB or better on receive.
- Oscillator phase noise of about -90 dBc/Hz or better at 10 kHz offset. Multiplying 10 MHz up to 5328 adds 54 dB to whatever noise the reference and its input stage have, so please don't be casual with that input.

Three SMAs. The antenna one is shared between transmit and receive, so the changeover is on your board. The reference is a sine, 0 to +13 dBm into 50 ohms, over a couple of metres of coax. The radio one carries 432 MHz both ways: half a watt from the radio on transmit, microvolts on receive. One day at 3 a.m. I'll key it with 5 W, possibly before the transverter has been told to transmit, and it should survive ten seconds of that. The half watt is far more than the mixer wants, so most of it becomes heat on your board every time I talk.

Control is a push-to-talk line that shorts to ground, and an open-drain output rated for 12 V, 200 mA to switch a bigger amplifier later. The order of switching matters: power must never be applied into a switch that is still moving, or into the receive amplifier. Two LEDs would do for me, one for locked and one for transmitting, and it must refuse to transmit when the reference is missing or the synthesizer isn't locked. A tiny processor to load the synthesizer is fine, as long as I never hear its clock in the band.

Power is a 12 V battery, 10.5 to 14.5 V, connected in the dark, so sooner or later backwards. Ideally under 400 mA on receive and under 800 mA on transmit. If you use a switching converter, remember that ripple on the oscillator or mixer supply comes out as whistles beside every signal.

Now the bit where I'm out of my depth. I first assumed ordinary FR-4, but a few per cent of batch-to-batch change in its dielectric constant moves a printed filter by 100 MHz or so, and my filters can't be much more than 200 MHz wide. I'm willing to pay for a proper low-loss RF laminate, but the board house only makes that as two layers, so all the supplies and control lines have to find their way round the RF. I can't tune anything beyond a screwdriver and a scalpel, and have no network analyser at home, though I can borrow one for an evening. A way to check the filters and the mixer separately would be worth some board area.

The ring is what I've read about most. It only cancels the oscillator if the two diode arms are electrically the same, and at this frequency a tenth of a millimetre is already about a degree of phase. Whether receive and transmit share one ring or get one each, I leave to you.

It goes in a soldered tinplate box, 111 x 74 mm and 30 mm high, screwed behind the dish: 0 to 45 °C, sometimes in full sun, often in fog. All three SMAs on the short ends, please; power and control come in through feedthrough capacitors in a long side. One more thing I was warned about: a closed box that size is wide enough to act as a waveguide at 5.7 GHz, so the output stage can talk to the low-level stages through the air above the board, and the lid can turn a stable amplifier into an oscillator.

No display, no beacon keyer, no power amplifier beyond the 100 mW. If something on my list costs far more than it's worth, say so and tell me what you'd accept instead.
