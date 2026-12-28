# Replacement electronics for shop calipers that kill their batteries

Our training workshop has sixty cheap 150 mm digital calipers, and every Monday a handful are dead. The "off" button only blanks the display. The rest stays awake, and a new cell can be gone in a month.

I want a new board for the sliding carriage. The beam keeps its original strip of copper T shapes, which repeat every 5.08 mm: crossbars about 4 mm deep, stems 2.5 mm wide and 5 mm long. The old board reads it through etched plates on its underside, without contact; yours must too.

**Reading.** Display to 0.01 mm, repeatable to 0.01 mm, and right within 0.03 mm over the full 150 mm. It must follow a hand moving at 0.5 m/s without losing its place. Millimetres or inches.

**Battery.** One LR44 or SR44 button cell in a holder. Call it 150 mAh, 1.55 V fresh, and usable down to 1.2 V. It has to last a year at 20 minutes awake a day. By my sums that means about 8 µA from the cell asleep and 200 µA awake. These cells also have several ohms of internal resistance, so gulps of current will show.

**Waking.** It sleeps after a few minutes and wakes when the carriage moves; people like that feature. But if it moved while asleep and the zero can no longer be trusted, it must say so. A dead caliper is a nuisance; a wrong reading scraps parts.

**Display and buttons.** A plain segment LCD on the upper face: sign, five digits, and some way to show mm or inch and a low battery. Use a stock glass if one fits; otherwise specify a custom one. Three buttons: on/off, zero, mm/inch. We print the housing, so window and button positions are yours.

The board has to fit in 68 x 26 mm and 7 mm total height, cell and glass included. The underside rides about 0.15 mm above the beam, so nothing can stand proud there, not even solder. The signals across that gap are femtofarads, with the display drive on the other face and a sweaty thumb on the housing. Swarf and a film of oil are normal; coolant is not. 10 to 35 °C.

Any low-power microcontroller; leave programming pads.
