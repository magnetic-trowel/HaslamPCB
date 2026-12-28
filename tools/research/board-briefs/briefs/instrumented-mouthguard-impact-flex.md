# Instrumented mouthguard circuit for measuring head impacts

A flexible circuit, sealed inside a custom sports mouthguard, that records how the skull moves when a player is hit. Helmet sensors slip; the upper teeth do not. Our sports-injury group will issue about forty. No live alerts, no diagnosis.

**Shape**
- The guard follows the upper dental arch. Parts may sit only in two cheek-side islands, each about 25 x 10 mm, joined by a strip no wider than 5 mm and about 60 mm long past the front teeth.
- Nothing on the biting surfaces. Finished height at the islands, cell included, 3.5 mm at most.
- The strip is bent to the arch once, then flexes slightly with every bite.

**Measurement**
- Three-axis acceleration to at least ±200 g, ±400 g preferred, at 1000 samples/s or more.
- Three-axis rotation rate to ±4000 °/s, at least as fast.
- Both sensors close together, rigidly coupled to the teeth, on one time base.
- A blow over a settable threshold, normally 10 to 15 g, saves 50 ms before and 150 ms after, with time of day to match it to video. Room for 400 events.
- It should know when it is on teeth, so a guard thrown in a bag records nothing.

**Power**
- One small lithium pouch cell, 25 mAh or less, for three hours of play plus margin. A month in a drawer should cost less than half its charge.
- Charged through the plastic by induction in a cradle, in about two hours. No exposed metal anywhere. The cradle is a separate job.

**Radio**
- Bluetooth Low Energy, used on the bench to unload and set up. It need not work in the mouth.

**Sealing and safety**
- The electronics are laminated between plastic layers at around 90 °C. The cell cannot take that, so it is connected afterwards and sealed in cold.
- Saliva will eventually find a pinhole. No single fault may take the outer surface above 43 °C or keep charging a damaged cell.
- Charging must be impossible while worn.

The usual failure is a cracked conductor or solder joint where stiff meets flexible. A one-piece flex with bonded stiffeners suits our supplier; rigid-flex does not. The rest is yours.
