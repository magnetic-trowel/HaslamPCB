# Receipt printer wing that runs from the Feather's own battery

Press a button, get a poem on till paper: that is our pocket printer. Inside is a Feather board, a single LiPo cell and a small 58 mm thermal printer modules. When it prints it grabs 2 A at 5 V. That means about 3 A out of the cell, the voltage drops and the Feather reboots halfway through a verse.

I'd like a wing that sits under the Feather and feeds the printer, never drawing more than 1 A from the battery pin, whatever the printer does. The difference has to come from energy stored on the wing.

The printer takes 5 to 9 V, never more. Its head is a plain heater, so more volts means more amps. An ordinary page of text averages about 0.5 A at 5 V. Our logo is a solid black block and takes the full 2 A for up to 0.3 seconds, once per receipt. If the supply sags the black turns grey; below 5 V it may reset.

The cell is 2000 mAh and I want to print until it is down to 3.4 V. Getting ready from empty may take up to ten seconds, and that first charge must obey the 1 A limit too. The Feather needs a signal that says "ready to print".

Between poems the unit sits on a shelf for weeks. The Feather must be able to turn the printer off completely, with the whole wing then using under 20 µA. Pulling the Feather's EN pin low should turn it off as well; the battery pin stays live when that happens. An unpowered printer mustn't be fed through its serial wires.

Serial is 3.3 V TTL, both directions, on the Feather's normal RX and TX. The printer needs a two-pin power connector and a three-pin serial one, impossible to swap.

It keeps the Feather width, 0.9 inch, and header positions, but can run up to 25 mm past the end away from the USB socket. Our Feather has an ESP32 with its antenna at that end, and Wi-Fi still has to work. Keep everything under 12 mm tall below the wing.

The Feather charges the battery. How you store energy is up to you.
