# Eight-channel motorised fader surface for a home mixing desk

One board, one USB cable to the computer, one 12 V supply. The faders follow the DAW, and let go the moment somebody touches them.

What attaches to it:

- **Faders:** eight Bourns PSM-series motorised slide pots, 100 mm travel, 10 kohm linear, connector version, with the touch track wired to a metal cap. I already have them. The motor is rated 10 V, must not see more than 11 V, and draws up to 800 mA starting or stalled.
- **Displays:** eight small SPI OLED modules, 3.3 V, about 30 mA each.
- **Per channel:** one push encoder and two lit buttons.
- **USB-C:** full speed, class-compliant MIDI. Data only; the computer must not end up powering motors.
- **Supply:** 12 V, 3 A desktop brick on a barrel jack. Somebody will eventually plug in the wrong polarity.

Limits that matter:

- A scene recall may send all eight faders end to end together. Finish inside a second without tripping the brick. Eight motors starting at once would ask for over 6 A, so total motor current has to be held down somehow.
- Reported position steady to 0.1 mm at rest, including while the neighbours are slamming about.
- Motor drive off within 20 ms of a finger landing. No false touches when motors reverse, and none missed because the player has dry hands.
- No audible whine from a parked or slowly moving fader. This sits a metre from the monitors.
- If the firmware hangs, no motor may stay driven against its end stop.

The panel dictates the layout. The faders screw to it at 30 mm pitch and hang below, each with about 150 mm of cable that I will make up. The board sits behind them, up to 245 x 100 mm, with displays, encoders and buttons showing through the panel in line with their faders. USB and power go on the rear edge.

My worry is that each touch line is a bare antenna running out to a hand, and it shares a cable and a fader body with a brushed motor and a wiper.

Processor, motor drivers, touch method and how you share out the current are your call.
