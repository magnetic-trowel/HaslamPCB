# Temperature logger label for frozen parcels

Could you help? A friend ships frozen food and the odd box of vaccine, and wants a cheap logger to drop in each parcel. The ones she has tried go silent in the freezer and wake up on the doorstep.

It should run 60 days at -30 °C on one CR2032, recording every five minutes, right to 0.5 °C from -30 to +10 °C. It advertises over Bluetooth Low Energy every three seconds or so, and a phone can set the limits or fetch the whole log. Whoever opens the box presses a button and one LED says pass or fail.

The cell worries me. Under 20 µA average would do. But the maker's curves work out near 200 ohms for a half-used cell at -10 °C, and stop there. A few milliamps of radio through that and the chip browns out. Whatever you do about that has to work at -30 too, and anything it draws counts against those 20 µA.

Before use it may sit switched off in a drawer for a year, cell fitted.

Make it luggage-label size, 35 x 60 mm, and at most 5 mm thick including the cell. It lies against frozen, wet or foil-wrapped things, and a phone should still find it from two metres with the box open. Afterwards it gets soaked in condensation. Keep it cheap: she'd use hundreds a month.
