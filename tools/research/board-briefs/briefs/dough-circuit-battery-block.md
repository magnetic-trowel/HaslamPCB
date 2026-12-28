# Short-proof battery block for conductive-dough circuits

Cheap 4xAA holders have already overheated and melted at our partner primary school. The children push LEDs and a small motor into lumps of salty dough and connect a battery, and eight-year-olds short it all lesson long. We need 24 safer battery blocks for a pilot lesson in five weeks.

One block holds four AA cells, alkaline or NiMH, and has three separate outputs so three children can share it. Each output ends in a short pair of leads and has to light a few LEDs (never with a resistor) or run the kit's motor, about 30 mA running and much more for an instant at start. It should work until the four cells are down to about 4 V.

When an output is shorted, a red light beside it comes on and the block buzzes modestly. The other two keep working, and the shorted one comes back by itself within a second or two of being cleared. The difficult bit is deciding what a short is: through dough it can still be a few ohms, and a starting motor looks much the same. False alarms would make the block useless for teaching.

Safety comes first:

- Nothing a child can touch gets more than warm, even with all three outputs shorted for a whole lesson.
- If any one component fails, the cells still can't deliver more than about 1 A, and only for a few seconds.
- Children will join outputs, and even two blocks, either way round. An output may see 13 V from outside in either polarity.
- Cells put in backwards do no harm.

It will be left on, so it should switch off after about 20 idle minutes, wake with one button, and barely touch the cells over a school year in a cupboard.

Salt is the slow killer. Leads come back with wet dough on them, and brine creeping in from the output end must not corrode the board or bridge two outputs.

The budget is about 7 euros per assembled board, so two layers and common parts. We'll print a case to fit. A microcontroller is fine, but the current limits must not depend on its firmware.
