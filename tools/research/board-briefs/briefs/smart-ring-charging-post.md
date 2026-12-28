# Charging post for smart rings

Interfaces first:

- **Input:** USB-C, 5 V only, no more than 1 W while charging. Data on the same port for logging.
- **Output:** one transmit coil wound on a 14 mm post above the board, on leads of about 40 mm. We wind it to the inductance you ask for, within 10 %.
- **Load:** our ring's flex coil, 6 turns at roughly 20 mm diameter, about 1.2 µH and 1 ohm. We can retune the ring to suit your operating frequency.
- **Back channel:** the ring switches an extra 20 mW load on and off, Manchester-coded at 1 kbit/s. It reports rectified voltage and current, and whether it is charging, full or too warm. The board must decode that from the coil side.
- **Also:** a 10 k thermistor inside the post and one dim status LED.

The rings are sealed in ceramic and epoxy around a 10 mAh lithium cell. Each needs about 60 mW at its coil. Sizes run from 16.5 to 22 mm inside, and people drop them on at any rotation, so coupling varies. Any surplus the ring receives becomes heat beside the cell, so regulate from the board.

What worries me is a plain gold wedding band dropped on the same post. It is a shorted turn, much like a hungry ring. Left there overnight, it must stay within 10 °C of the room, roughly 50 mW into it. A band may also land on top of a ring that is already charging. I'd rather the post sometimes stopped needlessly and retried than cooked someone's ring. In our first trial, input power alone could not separate them: the driver's own losses swamped the load.

With nothing on the post and no computer logging, draw under 25 mW from USB and notice a ring within two seconds.

Operating frequency is your choice. Tell us why, because we must pass radiated emissions with a coil that is effectively an open antenna, and the ring's Bluetooth syncs while it charges.

The board is round, 50 mm at most, in the cradle base, USB at the rim, post at the centre. Parts on the top must stay under 5 mm. A steel weight is glued below it, 4 mm away.
