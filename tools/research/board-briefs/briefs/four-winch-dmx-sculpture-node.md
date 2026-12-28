# Four-winch node for a ceiling of moving spheres

Thirty-two spheres of 200 g hang on thin cords from a ceiling, rising and falling in slow waves. I need the electronics that move them. Each node works four little winches, and eight nodes sit in a row about 2 m apart.

The motors are ordinary NEMA 17 steppers, 1 A per phase, moving up to 0.5 m/s. It hangs in a quiet gallery, so no whine and no fan. Every winch has a home switch at the top, since position is lost at power-off. A friction brake on the drum holds the sphere then.

Power is 36 V, daisy-chained. A node with all four moving takes about 1 A, so the first one passes 8 A or more. A whole row may start up together, sagging the far end, or be switched off together, kicking the rail up. A friend's eight-motor piece on 24 V hit 32 V that way and tripped its supply. Nothing on ours should die or trip.

Control is DMX, also chained, on proper cable. If I unplug one node for repair, the others must keep both power and data.

If DMX goes quiet for half a second, slow every sphere smoothly to a stop and hold it. No freezing mid-swing, and no dropping when data returns.

Any MCU you like, as long as I can reflash it from a laptop. People never walk underneath.
