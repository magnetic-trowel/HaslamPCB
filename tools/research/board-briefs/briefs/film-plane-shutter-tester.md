# Film-plane shutter tester for 35 mm cameras

**Purpose.** In an old mechanical film camera the springs tire and the curtains start to drag, so a shutter marked 1/1000 may give 1/600 at one side of the frame and 1/1400 at the other. The people who repair them buy their tools from us, and the sensors that plug into a phone's headphone socket look at a single spot and can't show this. We want a flat board that goes where the film goes, looks at three points of the frame, and sends the timing to a phone or laptop. First run is 200 units with a parts and assembly target of 15 euros, so it has to stay simple.

**How it is used.** The repairer opens the camera back, lays the board on the film rails, holds it with a rubber band, points the lens, set to about f/4, at a light panel and fires the shutter. A result should appear within a second. The next shot may follow two seconds later.

**What it measures.** Speeds from 1 s to 1/2000 s.

| Quantity | Needed |
|---|---|
| Exposure at each point | within 2 % at 1/1000 and slower, 5 % at 1/2000 |
| Travel of each curtain between the outer points | within 0.1 ms |
| Flash contact closing, relative to the shutter opening | -30 to +30 ms, within 0.1 ms |

Both kinds of focal-plane shutter must work: cloth curtains that cross the 36 mm width in about 13 ms, and metal blades that cross the 24 mm height in 4 to 8 ms. One arrangement of three sensors has to give useful travel times for both, without buying a second version or turning the board sideways.

**The light.** At 1/2000 a cloth shutter is a travelling slit about 1.4 mm wide, so a large photodiode never sees it fully open. Even a small one gets a ramp and not a step, because the curtain edge takes time to cross it. The point on that ramp where you call the shutter open therefore changes the answer. Customers will use anything from a tablet screen to a video lamp, a brightness range of at least 20 to 1. Results must not move by more than 1 % over that range. The reading also has to stay correct through a full one-second exposure. Some lamps are dimmed by switching them on and off quickly. In that case we would rather have an error message than a wrong number.

**Shape.** This is what makes the board awkward.

- It sits between the film guides, so it can be at most 34.5 mm wide.
- The frame opening is 36 x 24 mm. On the take-up side the board must end within 5 mm of the opening, because the teeth of the film sprocket stand up there.
- On the other side it can run on for up to 35 mm, over the empty cassette chamber, and that is where we expect most of the electronics.
- The camera side lies on the rails and must be bare and smooth where it touches them. Inside the opening, parts may stand no more than 1.2 mm proud. The curtain is only about 2 mm away, and touching it ruins a shutter.
- The camera body stands a few millimetres higher than the rails at both ends, so cables must leave from the rear face. A tug on a cable shouldn't lift the board off the rails.
- Some cameras load from the other side, so the board must also work turned through 180 degrees.

**Flash contact.** A half-metre lead goes to the camera's flash socket. The contact is a plain switch, often dirty, and it bounces. On many cameras it is wired in parallel with the hot shoe. Sooner or later somebody will leave an old flash fitted there, and those can put 200 V or more on the contact, in either polarity. Design for 300 V. The board, the phone and the user must all survive it, and connecting our lead must not set off the flash. We also want to read closures correctly with no flash present, which is the normal case.

**Phone and power.** USB-C is the only connection and the only power source. It must work on Android phones and on laptops without installing a driver, and draw less than 100 mA. No battery, no display. One LED to show after each shot that the light was bright enough would save a lot of support mail. Firmware updates go over the same port.

**Environment.** Indoors on a workbench, 10 to 35 °C. Handled daily, often straight after touching a synthetic jumper, so exposed parts need to tolerate static.

**Open.** Whether you digitise the light signal or use comparators, which microcontroller, which sensors, and how the lead attaches. The app is ours, and we only need raw edge times and light levels from the board. Medium-format cameras and leaf shutters are not part of this version.
