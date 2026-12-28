# Single-channel party-line intercom beltpack

Replacement beltpack electronics for community theatres that still own good base stations and a lot of microphone cable, but whose packs are dying. Volunteers wear these for a three-hour show, and up to 20 may sit on one line.

**Line, in and through.** Two three-pin XLRs, one male and one female, wired straight through so packs can be daisy-chained. Pin 1 is common, pin 2 is DC power, pin 3 is audio in both directions. The base terminates pin 3 once, with 200 ohms, AC-coupled. Normal speech is about -14 dBu there, and shouting is 15 dB more.

**Headset.** Four-pin male XLR: 1 mic return, 2 mic, 3 earphone return, 4 earphone. Dynamic mics of 150 to 1000 ohms give a millivolt or two; electrets need bias, selected inside the pack. Earphones run from 50 to 600 ohms, and we want 8 V peak to peak into any of them: some operators sit beside the PA.

**Controls.** Volume knob, sidetone trim reached with a screwdriver, a talk button (hold for momentary, tap to latch) with its lamp, and a call button with a lamp bright enough to notice in peripheral vision.

**Power.** The base supplies 28 V nominal, up to 30 V. After 100 m of thin cable and a full line, the last pack may see 18 V, and that must still give full performance. Below that it may get quieter, but it must not oscillate or put noise on the line. Idle current no more than 25 mA, and no more than 60 mA at full earphone volume.

Limits that make or break it:

- Across pin 3 each pack must look like at least 15 kohm from 200 Hz to 8 kHz, talking or not, and must stay out of the way when unpowered. Twenty packs at that figure already cost about 2 dB.
- Talk goes onto the same wire the earphone listens to. With the trim set, the wearer's own voice should be at least 25 dB down at 1 kHz, on a short cable or on 300 m of it (roughly 30 nF). The user can then turn some sidetone back up.
- Call is DC on the audio wire. Treat anything over 3.3 V as an incoming call; send at least 10 V when the button is held. A shorted line must not draw more than 30 mA from a pack. Neither edge should thump in other people's ears.
- Audio returns through the same conductor as everyone's supply current. If a pack's current follows the speech in its earphone, the whole line hears it, and with several packs the loop can motorboat. Keep the 200 Hz to 4 kHz part of the supply current under 1 mA RMS at ordinary listening level.
- Packs get plugged and unplugged mid-show. No clicks on the line, and no damage from static, from a cable shorting any two pins, or from power on the wrong pin.

The board and its connectors go in a belt case about 86 x 114 x 43 mm outside, line XLRs at the bottom, headset and controls at the top. It will be dropped, so say how the connectors are held.

How you cancel the sidetone, whether the talk latch is logic or a small microcontroller, and how the internal rails are made are up to you. We don't need a second channel, program audio or wireless.
