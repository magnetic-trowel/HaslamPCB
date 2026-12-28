# Steady 12 V from whatever USB-C charger is lying around

We sell small label printers and light tables that need 12 V. Customers lose the adaptor, buy a USB-C trigger cable, and send us the blown unit. The charger had no 12 V setting, so the cable passed 15 or 20 V instead.

We want our own adaptor board: USB-C in, 12.0 V out on a 5.5 x 2.1 mm jack, centre positive, within 3 % at any load. It should work from a 9, 15 or 20 V contract, 3 A each.

At assembly we set what the product needs:

| Output | Smallest charger that should run it |
|---|---|
| 1.5 A | 27 W |
| 3 A | 45 W |
| 4 A | 60 W |

If the charger can't support the setting, the output stays dead and a red light says so. Green means 12 V is present. It must not trip, restart and trip again while the printer clicks. Multi-port chargers are the sneaky case: they can cut our share when somebody plugs in a phone. Then I want a clean switch-off and the red light.

The printers have 2200 µF across their input.

It lives in a closed plastic case, 90 x 60 x 28 mm outside, on a shelf at up to 35 °C. At 4 A the case must stay below 60 °C. Two layers if possible.
