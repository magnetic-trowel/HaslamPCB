# Pi HAT that power-cycles one USB device at a time

Our pump-station cabinets have a Raspberry Pi 4 or 5 with a cellular modem, a radio stick and two USB drives. When the modem locks up, someone drives out and unplugs it. The Pi can only switch its USB ports as a group, which takes the drives down too.

I want a HAT with four USB 2.0 channels. A short lead from each Pi port goes in, the device plugs into a USB-A socket, and data passes through at the full 480 Mb/s. The 5 V for the devices comes from the cabinet's 5.1 V, 6 A supply on its own terminals, not from the Pi, and must never feed the Pi.

For each channel, software can:

- switch the 5 V on or off
- read the current, up to 1 A, to about 20 mA
- see that the limit has tripped, around 1.3 A

A short on one port must not disturb the drives.

Off has to mean off. The modem rides through a quick cut on its capacitors, so get its 5 V under 0.5 V within a second. One drive has its own mains adaptor and pushes 5 V back up its lead; that must go nowhere.

All ports come on when the cabinet gets power, and stay as they were while the Pi reboots.

Standard HAT outline and holes. Cabinet reaches 50 °C.
