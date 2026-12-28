# Resonance-tracking 7.5 MHz driver for an acoustic cell trap

We hold cells still in a glass microchannel with ultrasound. Today that takes three bench boxes beside every microscope, and the trap lets go mid-experiment when the chip warms and its resonance drifts. A 0.1 MHz error loses them. I want one board per microscope that locks and stays locked for a shift.

The load is a 5 mm piezo disc, about 1 nF, on 30 cm of coax. Drive it with a clean sine, 5 to 10 MHz, adjustable from 5 to 24 V peak to peak at the disc. That is up to 0.75 A peak, mostly reactive, so the output stage runs hot for almost no real power. It must stay stable with the disc or cable missing and survive a shorted plug.

The board should sweep to find the resonance, then hold a chosen voltage and phase between disc voltage and current. I need phase repeatable to 1 degree. At 7.5 MHz that is 370 ps, so mismatched measuring paths will look like drift.

Power is a 24 V desktop brick. USB for setup and logging, but it must run without the PC. Give me a lock light and a dry contact for the pump's stop input that opens when lock is lost.

It sits 30 cm from a scientific camera and must not stripe the images or warm the stage. No fan, because of vibration.
