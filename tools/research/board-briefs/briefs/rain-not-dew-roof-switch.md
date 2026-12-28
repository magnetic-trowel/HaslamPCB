# Rain switch for an observatory roof that ignores dew

The old sensor had bare gold fingers. It closed the roof on every dewy night and had corroded away by spring.

One small board sits outdoors on a mast, face up, tilted about 30 degrees. The face is a capacitive rain sensor of about 50 x 50 mm made in the board's own copper, sealed under mask and a film I'll add. Nothing soldered on that side. A copper heater beneath it keeps the face a few degrees above the air against dew, then dries it after rain.

- Three 2 mm drops anywhere on the face must trip it within 5 seconds.
- It stays tripped until the face has been dry for five minutes.
- Output is a relay contact, 24 V DC at 100 mA, closed only when dry and healthy. Lost power, a cut cable or a failed heater must open it, which closes the roof.

Supply is 11 to 14.5 V from the site battery over 20 m of outdoor cable, contact pair included, in lightning country. Heater 3 W at most, without cooking the face on a still summer day. Range is -15 to 40 °C.

The heater lies right against electrodes that must notice a fraction of a picofarad, so its switching and its warmth can both look like rain.

I'll pot the back. No processor: nobody here will maintain firmware.
