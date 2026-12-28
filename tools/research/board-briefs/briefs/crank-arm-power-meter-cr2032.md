# Left crank arm power meter on one coin cell

This board turns my left crank arm into a power meter, to train and race with all season. Low-power radio is new to me, so correct anything here that won't work.

I'll bond a full bridge of foil strain gauges to the back of an aluminium arm and solder its four wires to the board. I haven't bought the gauges; 350 ohm and 1 kohm are both easy to get; say which you want. I reckon a steady 200 W gives an average of only about 0.1 mV/V, and a full sprint peaks near 2.5 mV/V. I'm after 1.5 % on power once I've zeroed it at the start of a ride. That makes the allowed error a few microvolts, on metal that can leave a warm house and be 30 degrees colder an hour later. Please measure the arm's temperature too, so I can compensate.

Cadence, 30 to 150 rpm, should come from inertial sensing on the board, no magnet on the frame. Torque wants sampling around 50 times a second. Results go out once a second over Bluetooth LE as a standard cycling power sensor to a head unit on the bars, with my leg and the crank in the way.

Power is a single CR2032 I can swap by the roadside. I want 300 hours of riding from it, and it should sleep when the bike is parked and wake when I pedal. My worry: a 350 ohm bridge left on at 3 V eats 8.6 mA, more than ten times what the cell can afford. Pulsing it sounds obvious, but then every reading is taken just after a disturbance, and a radio burst can sag a cold, half-used cell in the middle of one.

It has to clear the chainstay, so everything including the cell must fit a 45 x 30 x 6 mm pocket, the cell under its own sealed cap beside the potted electronics. Any board outline is fine. The aluminium arm sits right behind it, antenna included, and only the outward face is plastic. Expect rain, jet washing and -5 to 45 °C.

I need programming pads. The radio chip, converter and firmware split are up to you.
