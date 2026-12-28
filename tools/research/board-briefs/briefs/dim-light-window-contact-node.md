# Battery-free window sensor for offices

Half the sensor call-outs in our forty office buildings are flat batteries. I want a window sensor nobody has to visit: open/closed plus frame temperature, sent as BLE advertisements to our ceiling gateways.

Its only power is a Panasonic AM-1801 indoor cell, 53 x 25 mm, giving about 19 µA at 3 V under 200 lux. Assume ten hours of that on weekdays, nothing otherwise. By my sums the whole node, including storage leakage, has to average around 10 µW.

- Send temperature every five minutes, and any window movement within two seconds. A window may stay open or shut for months; neither state may cost extra energy.
- Keep reporting through 86 dark hours, Friday evening to Tuesday morning.
- After a long closure it will be flat. At 200 lux it must be transmitting again within an hour. The last product sat half-started until someone held a torch to it.

A magnet on the moving sash works the contact. Temperature within 0.5 °C is enough. Range is one open-plan floor; frames run from -5 to 50 °C.

The board is 75 x 30 mm at most, with the cell on its face and 9 mm of height behind it. Frames are often aluminium, which has ruined the radio range of other sensors. They collect grime and condensation, and a ten-megohm leakage path would eat a tenth of the budget.
