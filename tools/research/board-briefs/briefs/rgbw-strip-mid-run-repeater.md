# Mid-run repeater for long RGBW strip

20 m cove, 24 V common-positive RGBW strip, one PWM controller at one end; far half goes dim. Board sits in the aluminium channel at 10 m, copies the four colours and drives the next 10 m from a second 24 V supply.

**In:** tail of the first run. Its positive plus four colour lines, pulled low when on, floating when off. As little as 20 V between positive and a line that is on. PWM 500 Hz to 2 kHz.

**Out:** two 5 m reels in parallel, 28.8 W/m. 3 A per colour, 12 A total.

**Must match at the join.** At 1 kHz a 1 % level is a 10 µs pulse. Output pulse width within 0.3 µs of the input, all four colours, or you see a step. Watch turn-off: a floating line on 10 m of strip comes back up slowly.

**Isolation.** Neither the supplies' positives nor negatives get joined. Either supply may come up first or be missing: no input, output dark. No flash at power-up.

**Heat.** Closed channel, 50 °C inside. Under 2 W total; the board can sit against the channel floor.

**Size.** 16 mm wide maximum, 8 mm tall including terminals, length up to 100 mm. Input one end, output the other; second supply wherever suits.

**Don't** make edges so fast that 10 m of strip becomes an aerial.

Must survive a reversed supply. No firmware. Two layers.
