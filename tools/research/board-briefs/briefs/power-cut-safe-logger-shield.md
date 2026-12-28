# Uno logging shield that finishes writing when the power goes

For my final-year project I have twelve Arduino Uno R3 loggers in greenhouses, with ordinary SD card shields. They run from 5 V USB wall chargers, and people unplug them to charge their phones. Three cards so far have come back with a wrecked file system, because the power went in the middle of a write.

I want a shield with a microSD socket and a battery-backed clock that sees the power going, tells my sketch, and keeps the Uno and card running long enough to close the file. A card may stay busy for 250 ms on one write, and closing a file takes several, usually far quicker, so I'm asking for half a second at 150 mA for everything together. The Uno's 5 V pin should stay above 4.5 V for all of that. Success is 1,000 random unplugs and no damaged card.

The charger would plug into a USB-C socket on the shield. My sketch needs two signals: "power is failing", and "enough energy is stored to start writing". Recharging can take up to 30 seconds, but the shield and Uno together must never pull more than 500 mA from the charger, even when flat.

What worries me is the Uno's own USB port, where I'll often have a laptop plugged in as well. On an R3, unless there is a decent voltage on VIN, a transistor joins the 5 V pin to the USB socket, and it conducts both ways. So whatever the shield feeds in could end up in the laptop, or the stored energy could drain into a laptop that is switched off. Neither may happen. With only the laptop connected it should still log, though it needn't survive an unplug.

The card is a 3.3 V part and the Uno's signals are 5 V. The Uno's own 3.3 V pin is too weak to run it. The clock has to keep correct time however abruptly the supply collapses, for two years on its coin cell.

Standard Uno shield outline, clearing the Uno's tall USB socket, with the card reachable from the edge. I need the analogue pins A0 to A3 free. Energy storage is your choice, but greenhouses reach 50 °C.
