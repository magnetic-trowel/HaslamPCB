# Watchdog for the earth rods on single-wire power lines

Our lines use one 12.7 kV wire and return the current through the soil. At each 25 kVA transformer pole, two rods carry it. If one is stolen or the ground dries out, the earth lead goes live where people and cattle touch it.

Split-core current transformers clip round each rod lead, and a larger one round the common lead for power. Read each rod from 20 mA to 5 A, 50 Hz, within 3 %. Also read voltage between the lead and a reference stake 20 m away: 1 to 500 V. Alarm at 20 V, or when one rod stops sharing current.

Lose both and that lead floats to 12.7 kV with no current flowing. The stake wire comes through an external 10 megohm high-voltage resistor. The board must survive and still alarm. Lightning puts kiloamps down the same lead.

An alarm means a red lamp flashing for a week and an 868 MHz message to a gateway 3 km off; otherwise, hourly reports. The box is plastic, antenna inside.

It should run from the common lead, which carries 1 A or more most evenings but under 50 mA overnight. Include storage for a month without harvest. Line faults put 200 A through for a second.

Expect -5 to 60 °C, dust and rain. The power core can be wound to suit, up to 4 cm² of iron.
