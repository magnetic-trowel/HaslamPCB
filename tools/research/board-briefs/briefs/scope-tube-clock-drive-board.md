# Drive board for 3RP1 oscilloscope-tube clocks

Three clocks in our small technology museum draw their faces on old 3-inch 3RP1 scope tubes, ten hours a day. Their hand-wired supplies fail twice a year, and each time an exhibit is dark for a week. I want one board that drives the tube, so I can swap it.

**In:** 12 V DC at up to 1.5 A, and a cable from the existing clock computer with X, Y (0 to 3 V across the full screen) and a 3.3 V blanking line, high for beam on.

**Out,** on flying leads to the tube socket:

- Four deflection plates, each swinging about 0 to 300 V in opposing pairs. The final anode sits near the middle of that range.
- Cathode, grid and focus. At 2000 V the data sheet gives up to 135 V for cutoff and 330 to 620 V for focus. This tube wants at least 1500 V between cathode and final anode; I'm after about 1850 V, so the cathode sits near -1700 V.
- Heater, 6.3 V at 0.6 A. It may not differ from the cathode by more than 140 V.

The computer draws numerals as strokes. A jump across the whole screen should settle within 15 µs with no hook or overshoot, driving about 25 pF per plate. Blanking has to reach the grid in under 1 µs, across that 1700 V, and hold indefinitely. Supply ripple shows as a wobbling trace; I'd like none visible.

If deflection or the computer stops, the spot burns a hole in a tube I can't replace: blank the beam by itself when X and Y stop moving, and stay blank through power-up and power-down. Cold heaters gulp current. A short on any output should shut the board down, not cook it.

Brightness, focus and X/Y centring must be safe to adjust live with a screwdriver. Everything must fall below 50 V within ten seconds of switching off, and a lamp should show that high voltage is present.

Dusty cabinets, up to 40 °C. Up to 160 x 120 mm, mounting holes at the corners, low-voltage cable on one short side and tube leads on the other.
