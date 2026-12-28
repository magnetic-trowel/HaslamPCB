# Video delay box between a gym camera and a TV

Interfaces and limits first, then the reasons.

- **In:** HDMI from a camcorder or action camera, up to 10 m of ordinary cable.
- **Out:** HDMI to any TV or projector, same picture format as came in, no scaling.
- **Formats:** 720p at 50/60 Hz and 1080p at 25/30 Hz, including the 59.94 and 29.97 variants. 8-bit colour, 16 bits per pixel in store is acceptable. No sound, no copy-protected sources.
- **Delay:** 2 to 60 s in 1 s steps, from one large knob with a two-digit display readable at 3 m.
- **Power:** 12 V, 2 A plug-in supply. Stay under 15 W; no fan.
- **Start:** live picture on the TV within 5 s of power-up, before the store has filled.

Volleyball and gymnastics coaches want athletes to land, walk to the screen and watch themselves. Today they do it with a tablet and the hall Wi-Fi, which drops out or blocks device-to-device links. This box has no network and no app.

Sixty seconds is the number that sells it, and it needs about 6.6 GB at 720p60 or 7.5 GB at 1080p30. The bandwidth is modest; the capacity is not. Soldered memory, a plug-in module, or lighter storage with compression are all open, but I don't want to see compression artefacts on a moving limb. The processing, video interface parts and supplies are your choice too.

The camera must only be offered formats the box can store, otherwise it will pick 1080p60 by itself. The camera's clock wanders and disappears; the TV wants one that does neither. One repeated or dropped frame every few minutes is fine; a torn picture or a TV that blanks and re-locks is not. If someone pulls the camera lead, the TV should keep its lock and show a plain screen.

Students will hot-plug both cables all day, often with the TV and the camera charger on different mains circuits, so expect static and ground current through the shields. Both HDMI sockets go on the rear edge with the power inlet, knob and display on the front. It sits on a TV trolley in a closed box at up to 35 °C, so the heat needs somewhere to go.
