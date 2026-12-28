# USB-C power inlet that drops into a DC jack's holes

Half the routers, synths and monitors on my repair bench have a broken barrel jack or a lost adaptor. I want a small board that solders in where the jack was and takes a USB-C charger instead.

It has to fit the common through-hole 5.5 mm jack, Same Sky PJ-002A pattern: same three pins, body 9 mm wide, 14.4 mm deep, 11 mm tall. I can live with 10 mm wide. The USB-C opening should be centred where the plug hole was, 6.5 mm above the host board.

I pick the voltage and the current it must have when I build it: 9, 12, 15 or 20 V, up to 3 A. If the charger can't give both, the output stays dead and an LED shows why. Not 5 V, not the next one down. Many chargers have no 12 V.

Synths are often centre-negative, so output polarity must be selectable at assembly too. Mind the metal shell when it is reversed. The jack's third pin is a switch contact; give me the option of leaving it open or joined to the sleeve.

Some of these products have 1000 µF or more at the input, so bring the output up gently.

Closed plastic case, 45 °C, no airflow. People also yank cables: that force must go into the host board, not the connector's solder pads.
