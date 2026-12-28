# Supercapacitor shutdown HAT for a Raspberry Pi 4 shop till

A Pi 4 runs the tills we sell to cafés. Someone trips the breaker with the panini press, the Pi dies mid-write, and we post out another SD card. We want a board that keeps it alive just long enough to shut down properly. We don't want a battery, because nobody will ever replace it.

**Time.** The Pi and its barcode scanner draw 5 W, with peaks to 2.5 A, and our software takes up to 8 seconds to close the database and halt. We'd like at least 15 seconds when new, so there is still enough once the capacitors have aged. A similar product was criticised for claiming a minute, so please show your sums, including capacitor tolerance and the voltage where your converter gives up.

**Power.** It arrives from a 12 V, 2 A adapter through a barrel jack on the board, and the board feeds the Pi 5.1 V through the GPIO header. Our case blocks the Pi's own USB-C socket. The Pi must not see a dip when the mains goes or comes back.

An empty bank looks like a short circuit, and it will be empty every Monday morning. The till should boot at once while the bank fills behind it. Ten minutes to refill is fine.

**Talking to the Pi.** One signal tells the Pi that mains has gone. One comes back: the last thing our software does is raise a pin to say it has halted. The board must then cut the 5 V, and restore it a couple of seconds later, or whenever the mains returns. Without that, mains coming back halfway through a shutdown leaves a halted Pi sitting there dark, and in a café that means a phone call to us.

**Fit.** Normal HAT outline and mounting holes, with 25 mm of height above the board and room for the ribbon cable to the Pi's display connector. We build this into our own tills only, so skip the ID EEPROM. It is a closed plastic box in a warm kitchen, near 50 °C inside, and long hours hot at full voltage are what wear these capacitors out. If you put cells in series, none may go over its rating because its neighbours are weaker.
