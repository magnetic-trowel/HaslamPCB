# Card payment link for a night bread locker

We sell loaves overnight from our own refurbished vending machine. The board sits on its MDB/ICP payment bus as a cashless device, passes each sale to our card terminal, and reports back approved or declined. When it hangs, we throw bread away, so it must recover by itself.

The machine side is the standard six-way MDB peripheral connection: Mini-Fit Jr type, on a short harness. A reply must start within 5 ms. Meet the MDB 4.3 loop limits: we draw no more than 15 mA when receiving, and pull the reply line below 1 V at 15 mA. Other devices share that line, so a dead or unpowered board must not hold it down.

The terminal side needs RS-232 on a male DE-9 wired like a PC's (data lines only) and a USB device port; we use one or the other. The terminal has its own mains adapter and must stay isolated from the machine. RS-232 must work with nothing in the USB port.

All power comes from the bus. It's nominally 34 V but can be raw rectified 24 V AC: 20 V RMS at worst, falling to zero 100 times a second, and 45 V peaks on a high line. Motors share it. Stay under 300 mA average.

It mounts inside the door, 0 to 50 °C, sometimes damp. Give me lights for bus traffic, terminal link and fault.
