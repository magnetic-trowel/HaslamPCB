# Self-adjusting magnet drive for a museum Foucault pendulum

A science museum has a 107 kg brass ball on a steel cable, kept swinging by an electromagnet at the top and an analogue box several decades old. The box has two knobs. After building work the pendulum stopped and nobody knew the settings. I want a replacement that finds its own settings, runs for years without attention, and tells staff when something is wrong.

The mechanics stay. Just below the pivot the cable carries an iron sleeve inside a ring magnet. Energising the ring pulls the sleeve towards whichever side it is already on. It adds energy if switched on as the cable passes centre and off as the ball reaches the end of its swing, on every half swing. Leave it on into the return and it takes the energy back and makes the cable wobble. The coil is about 100 ohms and I would assume a few henries. It ran at around 300 mA; allow 100 to 350 mA, regulated whatever the coil temperature.

Position comes from two light beams crossing at right angles where the cable hangs, about 200 mm across. The board drives two infrared emitters and reads two receivers, parts of your choice, all on cables up to 15 m sharing a conduit with the coil leads. The cable is 3.2 mm thick and, so close to the pivot, moves at only 10 to 25 mm/s, so it takes 100 to 300 ms to cross a beam. The centre of that slow shadow has to be found within a few milliseconds, in changing daylight, with dust building up on the optics. As the swing plane turns through the day it will at times lie along one beam, which stays dark or half dark for many minutes. The other must carry on alone.

Lengths of 6 to 30 m give periods of about 5 to 11 s; the board should learn its own. How long the cable stays in the beam also tells you the amplitude. Hold that within 2 % of a setpoint; the swing takes half an hour to answer a change.

Little power is needed. What matters is that the push is the same on both halves of the swing and in every direction. An uneven or late one slowly turns the straight swing into an ellipse, and then the plane no longer turns at the rate the wall plaque says. The coil's stored energy must go somewhere controlled, with the current gone within 50 ms of switch-off. A receiver that mistakes the coil switching for a cable crossing would let the board trigger itself.

Supply is an approved 48 V DC power brick; no mains on the board. After a power cut it must resume by itself if the ball is still swinging, and ask for a relaunch if it is not.

Staff need a small display with amplitude, period and state, one control for the desired swing, and a mutable tone while the magnet is on, because they judge the timing by ear. A dirty or broken beam, an open or shorted coil, a falling swing or lost power should close a volt-free contact for the building system.

It lives in a steel box on the top landing, up to 50 °C under a skylight. The magnet and beams need a scaffold. Choose parts for ten years of continuous running. Processor, sensing method and coil driver are open. No network connection.
