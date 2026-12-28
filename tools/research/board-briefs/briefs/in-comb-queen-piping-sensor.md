# Vibration sensor that lives inside the comb

Virgin queens pipe before an afterswarm leaves, and in our research hives we want to hear them. The last sensor was a microphone. It heard fans, rain and lorries, and the bees had glued it shut with propolis within a fortnight.

Piping travels through the wax, so this board gets pressed into the foundation in the middle of a brood frame and the bees build over it. It measures motion perpendicular to the comb, 20 Hz to 1 kHz (toots and quacks sit between 200 and 500 Hz), with noise no worse than 30 µg/√Hz above 100 Hz. It streams every sample, digitised on the board, down 1.5 m of thin flat cable to the Raspberry Pi in a box outside. The Pi also powers it, from 5 V or 3.3 V.

Being there must not change the comb. Keep the whole thing within 45 x 20 mm, 4 mm thick with its coating, and under 5 g. Keep it under 20 mW too, because the bees notice a warm spot. A stiff cable will drag on the board and shake it, and its supply will carry the Pi's noise.

It stays in all season at 35 °C, in high humidity and formic acid mite treatment. Bees chew anything soft and gum up any gap. Leave no open contacts.

Sensor type, data link and how the cable attaches are yours to choose.
