# M-Bus adapter for pulse-output water meters

The cold water meters in our housing co-op's flats have only a dry reed contact, one pulse per litre. The heat meters already sit on a wired M-Bus riser, and I want these on it too: one small potted board per meter, read like any other slave.

Two wires go to the riser, either way round, at 12 to 42 V depending on distance and data. Two go to the reed, up to 3 m away: at most five bouncy pulses a second. A meter can stop with its contact closed for weeks.

All power comes from the bus. Each adapter must be exactly one unit load: a steady 1.5 mA at most, whatever the voltage or the processor is doing, because the master reads replies as current steps on top. Roughly half a milliamp is left for everything else. A failed adapter must not take the riser down.

Water still flows when plumbers or electricians switch the riser off. Keep counting for 12 hours without it, and never lose the stored total after that. I don't want a battery buried in potting.

300 and 2400 baud. Address and starting reading are set over the bus; programming and testing happen before potting.

It goes in a 60 mm round wall box, so 40 x 40 mm and 12 mm tall at most, 5 to 45 °C and damp.
