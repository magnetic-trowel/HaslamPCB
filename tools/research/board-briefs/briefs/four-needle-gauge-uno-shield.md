# Four-needle gauge shield for the Uno

Our customers build home cockpits and replacement car dashboards around an Arduino Uno R3. We'd like to sell them a shield that runs four needles from one USB cable.

The needles use X27.168 gauge motors: two coils each, 5 V, up to 20 mA per coil, 315 degrees between end stops. Each hangs on up to 30 cm of four-wire cable. They should sweep at 200 degrees per second without visible ticking, so finer than the motor's own third-of-a-degree steps. There is also a 12 V LED backlight for each gauge, 20 mA apiece, all four dimmed together down to a faint glow for night flying.

Everything comes from the PC's port, 500 mA including roughly 50 mA for the Uno. It only just adds up, and the coils and the 12 V share the rail that feeds the Uno and its USB link. A full sweep mustn't upset the connection or make the backlights shimmer.

Opening the serial port resets an Uno. At present that makes the needles twitch and the lamps flash. Keep coils and lamps off until the sketch says otherwise, then a calm sweep to zero.

It mounts behind the panel, Uno towards the panel, so all cables must plug in from the back. Key the gauge plugs. Normal Uno shield outline, clear of the Uno's metal USB socket, and leave the serial pins and I2C free.
