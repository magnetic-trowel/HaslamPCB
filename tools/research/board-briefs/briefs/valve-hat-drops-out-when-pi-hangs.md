# Eight valve outputs that let go when the Pi hangs

You know the pneumatic clamping jig in my garage? Last week its Pi 4 froze with a clamp shut, and shut it stayed. I'd like a proper HAT+ for it.

It switches eight 24 V solenoid valves, 0.5 A each, sometimes all on for minutes. The valves share a common negative, so switch the positive side. Each has its own two-wire cable of up to 5 m. The 24 V comes from the cabinet supply (20 to 29 V) on its own terminals. The Pi keeps its USB-C supply, and neither should ever power the other.

The bit I care about: my program sends a heartbeat, and if that stops, every valve drops within one second. Assume the Pi can die with any pin high, low or floating, or be halted with its 5 V still up and its 3.3 V gone. A heartbeat stuck at either level counts as dead. Once tripped, they stay off until my program deliberately re-arms them.

Coils are roughly half a henry and their current must be gone within 10 ms, even all eight at once. A plain diode across the coil was too slow.

Cables get crushed, so tell me which valve is shorted or missing, by number, while the others carry on.

The emergency stop is separate and cuts the 24 V upstream. Pluggable terminals, and a light per valve.
