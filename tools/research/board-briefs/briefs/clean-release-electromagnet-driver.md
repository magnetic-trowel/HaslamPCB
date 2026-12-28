# Electromagnet driver that lets go cleanly

My little pick-and-place arm sorts laser-cut steel shims, 0.5 mm thick and a few grams each. It lifts them with a 24 V electromagnet and that half works beautifully. Letting go is the trouble. When the current stops, a trace of magnetism stays in the core and the shim, and the thin ones hang on for a second or two, then drop wherever they please.

A short push of current the other way fixes it. I proved that by swapping the leads by hand. Too little and the part still clings; too much and it gets magnetised the opposite way and clings again. The right dose depends on the part, so I want two knobs and a board that does the same thing every time.

**The magnet.** 0.5 A at 24 V when cold, so about 48 ohms, and I measured roughly 0.4 henry with a part on. It hangs on 1.5 m of cable that runs beside the arm's motor wiring. After an hour of holding it is too hot to touch and its resistance is up by a fifth or so. The release setting mustn't drift because of that, which rules out simply applying a fixed voltage for a fixed time.

**What it should do**

- Input high: full hold, for as long as I like.
- Input low: take the hold current away quickly, drive the set reverse current for the set time, then off. One pulse, and it ends at zero without swinging back.
- Strength knob: 5 to 50 % of the hold current. Time knob: 2 to 50 ms, counted once the reverse current is flowing.
- With both knobs near the middle, a shim should be free about 40 ms after the input drops.
- If the input goes high again mid-pulse, go straight back to holding.

The input comes from an arm controller that might be 3.3 V, 5 V or 24 V logic, so take any of them. If that wire falls off, treat it as low. Powering up with the input low must leave the magnet dead, with no stray pulse. I pick about one part a second.

**The supply.** This is the bit I got wrong on the breadboard. The magnet stores around 50 mJ, and when you reverse it quickly most of that comes back into the 24 V line. My supply can't absorb it, and the same line feeds the arm's stepper drivers, which die not far above 30 V. I saw it jump past 35. Please keep the rise under 2 V, even with the magnet board alone on the supply. A shorted or unplugged magnet cable shouldn't hurt anything either.

I'd like to do without a processor. The behaviour is simple and I'd rather fix it with a meter than a programmer, but if you see a strong reason, tell me. Two lights would help, one for holding and one that blinks visibly on each release, even a 2 ms one.

It bolts to the base of the arm in open air, in a room that reaches 35 °C. Keep it to about 70 x 50 mm, with screw terminals for power, magnet and input along one edge, and knobs I can turn with fingers, marked so I can write down a setting and return to it.
