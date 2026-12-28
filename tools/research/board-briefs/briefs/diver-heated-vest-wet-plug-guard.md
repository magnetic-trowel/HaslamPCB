# Wet-plug power guard for a diver's heated vest

Unplug a heated vest under water and its battery lead still has 12 V on bare pins. The pins rot and the pack goes flat. Blanking caps get lost.

I want a board inside the battery canister that keeps the lead dead until a real vest is on it. The pack is three lithium-ion cells in series, 9 to 12.6 V; a short draws 100 A. Vests are plain resistive heaters, 55 to 110 W at 12 V, so 1.3 to 2.7 ohms and nearly 10 A at full charge. A flooded connector can look like ten ohms or so. Tell them apart with less than 0.8 V across the pins, so nothing electrolyses.

Divers plug and unplug with the heat on. Connecting must not spark. A shorted lead must be cut off within 10 µs, an unplugged or severed one within a few milliseconds. After a fault it stays off until the vest has gone and come back. One failed power transistor must not leave the heat stuck on.

Three heat levels and off, chosen by sliding a magnet along the outside of the canister.

It fits a 46 mm circle, 12 mm high, fully potted, so lose no more than 1 W at 10 A. Packs sit for two months with the lead wet, so idle draw stays under 100 µA average.

Charging has its own port.
