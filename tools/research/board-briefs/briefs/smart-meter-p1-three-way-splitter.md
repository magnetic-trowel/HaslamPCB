# Three readers on one smart-meter port

Dutch and Belgian electricity meters have a single P1 customer port, and our buyers own three things that want it: an energy display, a car charger and a home controller. We want a small wall box with one RJ12 in and three RJ12 out, doing it in plain hardware. No firmware to support.

Each reader should think it has the meter to itself. If any of them raises its data request, the meter is asked to send; a port that isn't asking stays silent. Unplugging, shorting or switching off one reader must not disturb the others. Joining halfway through a message is fine.

Data runs at 115,200 baud, slower on old meters, from an open-collector, inverted output, and each of our ports must look the same. The meter's request input wants 4 to 5.5 V and takes up to 10 mA.

The readers get their 5 V from a USB-C phone charger, up to 250 mA per port, never from the meter. That side must stay electrically isolated from the meter's side, and nothing may feed the meter's 5 V pin.

The catch is older meters. Newer ones offer 5 V at the socket, but some old ones leave that pin empty, and we want one product for both.

It should fit a 70 x 50 mm board with the USB socket and all four RJ12s reachable, and survive static from people's hands.
