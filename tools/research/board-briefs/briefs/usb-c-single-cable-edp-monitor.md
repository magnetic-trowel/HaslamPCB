# One-cable monitor board for panels saved from scrapped laptops

When a technician's laptop dies the screen is usually fine, so our workshop now has a shelf of 13.5 inch, 2256 x 1504 panels (BOE NE135FBM-N41). I want to turn them into second screens for our service vans: one USB-C cable to the laptop, picture and power both. We tried ready-made driver boards. They need two cables or a dock, and the captive USB-C plugs break off. So this needs a sturdy receptacle.

**The laptop side.** The laptops output DisplayPort over USB-C. The board has to ask for that mode, take all four lanes, and work with the plug either way up. Nothing on it needs USB data, but if the laptop or cable can't do video, a technician should be able to tell from an LED rather than phoning me. Most calls I get are "black screen", so please make no video, no power agreement and panel fault look different.

**The panel side.** It takes a 40-way, 0.5 mm eDP cable, I-PEX 20455-040E connector at the panel; I'd like the same connector on the board and a standard cable between, about 200 mm long. Check pin order through the cable before committing, because a mirrored connector puts backlight voltage where data should be. From the panel datasheet:

| Item | Requirement |
|---|---|
| Video | 4 lanes at 2.7 Gbit/s, AUX, hot-plug out |
| Logic supply | 3.0 to 3.6 V, 202 mA max, inrush to 2 A |
| Backlight supply | 5 to 21 V, 2.9 W max |
| Brightness | enable line, plus PWM at 200 Hz to 2 kHz |

The panel is fussy about order: logic supply, then link, then backlight once there is a valid picture, and the reverse on the way down. It must also stay off for at least half a second before restarting. Technicians pull the cable without warning, dozens of times a week.

**Power.** Everything comes from the laptop. Assume 5 V only. Many ports never offer more, and after a long cable I've measured 4.5 V, which is under the backlight's minimum. I want full brightness from any port that offers 5 V at 1.5 A. If less is on offer, start dim and stay on instead of flickering through resets. The board must also survive a charger being plugged in by mistake, and it must never drive power back into the laptop.

**Controls and service.** Two buttons for brightness, remembered after unplugging. Firmware must be updatable on the bench without special tools, and I need to own its source: a laptop update has broken a bought dock before. If the negotiation chip needs its own configuration file, it should live on the board.

**Mechanics.** It goes in a printed base below the screen, 90 x 40 mm at most and 6 mm high above the board. USB-C is in the middle of one long edge, the panel connector on the other, buttons to one side. Vans run from 0 to 45 °C, dusty, and full of static.

What worries me most is the picture dropping out now and then. The lanes pass through two connectors, a cable of unknown quality and whatever sorts out the plug orientation, and an occasional blink is harder to diagnose than a dead board. Whether the signal needs boosting on the way is your decision.

No touch, sound, HDMI or battery.
