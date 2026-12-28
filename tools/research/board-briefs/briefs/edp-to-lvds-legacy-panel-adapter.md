# eDP to dual LVDS adapter for a machine's existing panel

Our machine's embedded PC is obsolete. Its replacement only offers eDP, but the bezel and the 1920 x 1200, 60 Hz, 24-bit dual-channel LVDS panel are staying. I need the adapter.

The PC side is two lanes at 2.7 Gbit/s on the usual 30-pin notebook-panel connector. The panel side is a 40 cm loose wire harness that we make: ten LVDS pairs, the data ones at about 540 Mbit/s, plus panel logic power. The panel has no EDID, so the adapter must supply one.

Power is the cabinet's 24 V: 19 to 30 V, shared with contactors. Today's panel takes 5 V at 1.2 A, 3 A for a moment at switch-on; other machines have 3.3 V or 12 V panels, up to 1 A. The backlight unit wants 12 V at 2.5 A plus 5 V enable and PWM signals, on its own cable.

One board has to cover all of these, with either LVDS bit mapping and each panel's own power-up timing. Someone will fit the wrong setting. That may give a wrong picture; it must never put 12 V on a 3.3 V panel, or drive LVDS into an unpowered one.

That harness will be the best aerial in the cabinet, and the machine must pass its emissions test again.

-20 to 70 °C, no fan. Bridge chips are thinly stocked; we can supply reels.
