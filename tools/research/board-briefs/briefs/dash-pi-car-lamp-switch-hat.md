# Raspberry Pi HAT that listens to eight wires in a car

A Raspberry Pi 4 or 5 behind the dashboard of an older 12 V car needs to follow side lights, both indicators, brake, reverse, two doors and washer level. I want a HAT that turns those eight wires into GPIO inputs.

Some wires go to +12 V when active. Door switches instead pull a courtesy lamp's wire to ground, and the washer float is a bare contact to ground with nothing feeding it. The installer should be able to set any channel for any of these without soldering.

On and off must read correctly from 9 to 16 V. The board also gets car ground and an ignition-switched 12 V feed.

The catch is parking. The Pi is off and the ignition feed is dead, but the door wire still sits at 12 V through its lamp. Current creeping through that lamp must not wake the board or Pi, and LED replacements glow on very little: allow 50 µA per wire. An active input may take 2 mA.

A car this age has no load-dump clamp. Expect 87 V, decaying over 400 ms, on any wire, and spikes of either polarity from relays.

Standard HAT outline, holes and ID EEPROM, clearing a Pi 5 cooler. Screw terminals for 0.5 to 1.5 mm² wire, usable with the HAT fitted. Isolation is optional; the Pi's charger shares the car's ground anyway.
