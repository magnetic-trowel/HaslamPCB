# Replacement electronics for a coffee strength refractometer

My pocket coffee refractometer died and the maker no longer services it. The case, glass prism (index 1.517) and hinged lid are fine, so I want a new board.

A drop of coffee sits on the prism. An LED lights the glass from below, and the boundary between total reflection and leakage falls as a light-to-dark edge on a linear image sensor. Coffee strength moves the edge. LED and sensor belong on this one board, wherever suits you; I'll 3D print a black block to hold the prism over them.

It should cover 0 to 20 % dissolved solids and repeat within 0.02 %, with an answer five seconds after I press the button. With about 40 mm from prism to sensor, 0.02 % shifts the edge by only 2 micrometres, a fraction of a pixel.

Temperature is the other enemy: 0.3 °C in the drop looks like 0.02 % of coffee. I need the temperature of the glass beside the drop, not that of the board (a probe on short wires is fine), and nothing should warm the prism during a reading.

Power is two AAA alkalines in the case's own compartment, used until they sag to 2 V, and should last a year at ten readings a day. It needs a small display, a measure button and a zero button.

It must fit 90 x 38 mm. Coffee gets spilled.
