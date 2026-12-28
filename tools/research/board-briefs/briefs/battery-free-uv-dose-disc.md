# UV dose disc, no battery, read by phone

Hi,

**What it is**

A 12 mm disc for people with light-sensitive skin. It sticks to a watch strap or hat brim, adds up UVA all day with no battery, and shows the total when a phone touches it. The same tap can reset it. I'll seal it in clear silicone, so no connector: it goes swimming.

**How it should work**

Sunlight drives a photodiode, and the diode's own current charges a storage capacitor. The phone's field powers the reading. Our app speaks ISO 15693; TI's RF430FRL152H or similar suits it.

**Numbers**

- A long summer day, 100 J/cm² of UVA, in range
- Steps of 2 J/cm² or finer
- Within 20 % of a UVA meter beside it, after 8 hours
- Reads within three seconds, phone touching
- Under 3 mm thick before sealing, flat on the back

**What bothers me**

Full sun gives you a microamp or less, and the published version of this idea lost tens of nanoamps, mostly inside its capacitor. The app knows the time since reset, so it can correct a steady loss, but not one that changes with damp or fingerprints. In the dark, the charged capacitor also sits across the diode.

The antenna is tiny, and everything else sits on it or inside it.

**Over to you**

Diode, capacitor, coil, and how we program and calibrate it before sealing. Two layers.
