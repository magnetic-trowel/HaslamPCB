# Clock and SYSREF card for eight radar digitisers

You've done more clock trees than I have, so I'd rather ask before I draw this badly.

We're building a small receive array in our university lab: eight digitiser boards, one per antenna element, sampling a 70 MHz IF at 250 MS/s. They use JESD204B subclass 1, so each needs a 250 MHz device clock and a SYSREF. At the moment we feed them from a bench splitter, and each power-up gives a different sample offset between boards. We recalibrate every morning and the beam still points somewhere new after lunch. I want one card that feeds all eight and brings them up the same way every time.

**In.** One SMA for the lab reference, a sine at either 10 or 100 MHz, 0 to +13 dBm into 50 ohms. If the reference disappears the outputs should coast on the card's own oscillator with a warning, not stop or jump. A second SMA on the front panel takes a sync pulse, 3.3 V logic, from the radar controller. It isn't synchronous with anything. When it arrives, every digitiser must see SYSREF on the same clock edge, within 10 ms or so.

**Out.** Eight pairs of differential outputs, one clock and one SYSREF per digitiser, so sixteen differential signals and thirty-two coax leads. The leads are 1.5 m of RG-316, already cut to matched lengths, with MMCX plugs at the digitiser. At our end I don't mind which coax connector you use, provided it locks and I can unplug one lead without disturbing its neighbours. The digitiser clock inputs are AC-coupled, 100 ohms differential, and want 0.6 to 1.6 V peak to peak differential. The SYSREF inputs are DC-coupled LVDS.

SYSREF is 7.8125 MHz, 1/32 of the clock. I want it sent as a short burst and then held quiet, because its ninth harmonic is 70.3 MHz, right in our IF. That's also why it can't be AC-coupled.

The numbers I care about:

- Skew between any two device clocks under 100 ps at the connectors. A fixed error I can calibrate out.
- That skew, once calibrated, stays within 20 ps across power cycles, resyncs and 15 to 35 °C. This is the one that matters: 20 ps is already half a degree of phase at our IF.
- SYSREF edges at least 500 ps clear of the sampling clock edge at every digitiser, with some adjustment, since the clock period is only 4 ns.
- Clock jitter under 200 fs RMS, 12 kHz to 20 MHz.

I don't need a known phase against the 10 MHz itself, only between the boards.

I'd been looking at the LMK04832, mostly because it's made for JESD204B and a colleague has used one. But I count fourteen outputs and I need sixteen, so it needs help: a second chip, or buffers after it. I can't tell which is better. Two chips have two sets of dividers to line up, while buffers add their own skew and drift. What I can't live with is channels that drift apart because they came by different routes. Another chip is fine if you can actually buy it.

**Running it.** It should come up by itself with no PC attached, so a small microcontroller has to load the settings at power-on. USB-C is for changing the settings, nudging delays and reading status. I also want front-panel LEDs for reference present, locked and synced, and a spare 3.3 V logic output that says "locked" to the radar controller. Once running, the micro should have nothing to do and make no noise.

**Power and box.** The supply is a 12 V rack rail that also runs fans, so it's not clean. Please stay under 12 W. It lives in a 1U box with gentle airflow from one side. The card can be up to 220 x 160 mm. The two SMAs, USB and LEDs belong on the front edge. The thirty-two outputs can be anywhere, since the leads leave through a slot at the back.

What worries me is heat as much as routing. A clock chip like that burns 3 W or more, and if it warms the channels on one side of the card more than the other, the skew walks as the box warms up. The other thing is supply noise: a spur from a switching regulator on the oscillator's rail would show up in all eight channels at once, exactly coherent, so averaging across the array won't remove it.

The digitisers, leads and box are done. Settings software beyond a simple serial command set can wait.
