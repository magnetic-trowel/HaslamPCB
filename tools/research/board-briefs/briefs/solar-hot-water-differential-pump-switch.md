# Pump controller for a solar water heater

The solar water heaters on off-grid farmhouses need a controller that can be repaired with a meter. No microcontroller, no display. It compares the roof collector with the tank and runs a 12 V brushed circulating pump, 2 A running, 8 A at start.

- Pump on when the collector is 8 °C hotter than the tank, off when the gap falls to 3 °C. A trimmer for each.
- Once started, it runs at least two minutes, or cold water from the pipe makes it chatter.
- Collector below 4 °C: run the pump until it warms a little.
- Tank above 80 °C: pump off, whatever else asks.

Sensors sit on up to 20 m of two-core cable, strapped beside the pump wires. The tank stays below 100 °C, but a dry collector goes from -20 to 150 °C. The gap needs to be right within 1 °C while the tank is between 20 and 70 °C. Choose the sensors.

A broken or shorted roof sensor can pass for a frosty night or a blazing day. Either fault, on either sensor, must stop the pump and light a red lamp. Nearby lightning shouldn't kill the board.

Supply is a lead-acid battery on a solar charger, 11 to 15 V, sometimes connected backwards. It lives in a damp shed. Screw terminals and a replaceable fuse, please.
