# Garage gate backup that tests its own battery

Most of the gate backups I get called out to had a dead battery in them, and nobody knew until the power went. I want a board that finds out first.

It sits between a 15 V, 5 A adapter and a 12 V gate opener, with a 7 Ah sealed lead-acid alarm battery alongside. The opener draws up to 3 A while moving, next to nothing otherwise, and accepts 10.5 to 15.5 V. It must not notice the mains going, even mid-swing.

Too much voltage dries these batteries out over the years. The maker says 13.5 to 13.8 V float at 20 °C, 18 mV less for each degree warmer, and no more than 2.1 A charging. The garage goes from 0 to 40 °C. At 10.8 V, let go of the battery completely.

Once a week, load the battery about as hard as the gate does, long enough to tell a tired one from a good one. That's some 36 W of heat in a closed plastic box. If the mains fails or somebody opens the gate during a test, the gate still has to work.

A failed or missing battery gives a short chirp every minute until it's changed. One button silences it for a day and also starts a test.

Screw terminals, with spade leads for the battery. Someone will connect that battery backwards.
