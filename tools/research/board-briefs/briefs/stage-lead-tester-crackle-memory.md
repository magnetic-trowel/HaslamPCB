# Stage lead tester that catches the crackle

Our small PA hire shop gets back a crate of leads after every show, and somebody has to find the bad ones, usually behind a stage in poor light. The testers we have bought either say "OK" to a lead that crackles, or need a chart to read. We'd like our own: a box the size of a paperback, two AA cells, no firmware to maintain.

**Sockets**

- XLR female and XLR male
- Two 6.35 mm three-contact jacks
- Two RCA sockets
- Each family is wired as the usual equivalents, so an XLR-to-jack or jack-to-RCA lead can be tested too. One lead at a time.

**Showing the wiring**

- A 4 × 4 grid: near end down the side (1, 2, 3, shell), far end across the top. A light at a crossing means those two are joined. A good microphone lead makes a diagonal.
- Swaps, shorts and opens must be readable from the grid without thinking. A light must never glow, even faintly, because current found its way round through other lights or through a shorted lead.
- The XLR metal shell is a contact of its own at both ends. Some leads tie it to pin 1 and some deliberately don't. We want to see which, not have it judged, so the sockets themselves must not make that link.
- A two-contact jack plug will bridge ring and sleeve in our socket. That's fine, it will be printed on the lid.

**Catching the crackle**

- Press a button to arm, then wiggle. If any connection that was there at arming opens for 1 ms or longer, a red light comes on and stays on until the button is pressed again.
- That goes for every connected conductor, screen and shell included. A grid that steps through the wires slowly enough for the eye will be looking away at the wrong moment.
- Leads run up to 50 m, about 5 nF between cores. A broken wire in a long lead must not look joined because of that.
- Below 10 ohms is joined, above 1 kilohm is broken. In between, we don't mind.

**Power**

- Works from fresh cells down to 2.0 V for the pair, with every light still clear in a dim room. Even a red LED struggles at that voltage.
- Under 20 mA average in use.
- Nobody will remember to switch it off. It should turn itself off five minutes after the last button press, whatever is plugged in, and then draw under 5 µA.

**Abuse**

- Sooner or later someone will plug one end into a live desk with 48 V phantom power on it. It needn't read correctly, but it must survive.
- Sockets see thousands of insertions, with up to 20 N on each XLR, and people pull leads out sideways. The board should not be what holds them. All sockets and lights face the lid.

Through-hole or surface-mount, whichever suits. We don't need cable length, resistance readings or a tone generator.
