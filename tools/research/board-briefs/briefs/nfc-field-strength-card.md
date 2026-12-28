# Battery-free NFC field checker, credit-card size

**Need.** Our installers fit 13.56 MHz readers behind panels and next to metal frames. When a card reads badly they cannot tell whether the field is weak or the card is poor. We want a card they hold against the reader that answers "is there enough field here?" at a glance. All its power comes from the reader's field: no battery, no microcontroller.

**Display.** Five LEDs in a bar, readable indoors at arm's length. They light in turn at 1, 1.5, 2.5, 4.5 and 7.5 A/m (rms). The second is the weakest field a standard card must work in, the last the strongest; print that beside them. Each step within 15 % of nominal in the light-load setting, 10 to 40 °C.

**Voltmeter points.** Two pads for a handheld meter, giving a DC voltage that follows a conversion printed on the card to within 15 % over the same range.

**Load setting.** The installer chooses how much the card draws from the field: like a small memory tag (under 5 mW in total at 1.5 A/m) or like a hungry secure card (about 20 mW). In a field that is not disturbed by the card, both settings should show the same bar to within one LED. Then, if the bar drops on a real reader when the switch moves, the installer knows the reader is sagging.

**What makes this awkward.** The measurement and the load share one coil. Every LED that lights takes power from the voltage being judged, and that invites flicker at each step. A strong field has to be limited to something the parts survive, yet the upper two steps must still be told apart. The card should survive resting in 12 A/m and stay cool enough to hold. Our readers have a carrier-on service mode, so the field is steady apart from gaps of about 3 µs while data is sent; those should not show.

**Form.** Standard card outline, 85.6 x 54 mm, coil printed on the board. Parts on one face only so the back sits flat on the reader, and nothing taller than 2 mm except the load selector.

**Cost.** Two layers, common parts, batches of 200. Coil and circuit are yours.
