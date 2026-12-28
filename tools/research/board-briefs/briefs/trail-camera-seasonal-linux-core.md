# Trail camera electronics for a three-month unattended wildlife survey

Counting small and medium mammals takes a grid of forty to sixty cameras. Commercial units fill their cards with moving grass, and nobody can change what they do. We want our own camera core: it sleeps almost all the time, wakes when something warm walks past, takes pictures under invisible light, decides on the spot whether there is an animal in them, and stores only those that matter. A camera is strapped to a tree in spring and collected about 92 nights later. One that dies in week seven leaves a hole in the data set that no statistics will repair.

## Energy, which decides everything

The supply is eight AA lithium iron disulfide cells, arranged as two parallel strings of four. That is nominally 36 Wh. We count on only 70 % of it, because nights reach -20 °C and the load is heavy. A fresh string measures 7.3 V open circuit; a nearly spent cold one can sag to 4.0 V while the flash is on, and the camera must still finish what it is doing. These are primary cells: one string must never charge the other, and people do put cells in backwards.

Plan for 30 triggers per night, false ones included. Each may take no more than 32 J out of the cells, conversion losses included. That leaves room for about 8 s of processor and camera at 2.5 W and half a second of flash at 10 W. Between events the whole board may draw 50 µA from the battery, sensor and clock included. The sleep figure is a small part of the season's total if it is met, and it ruins the season if a forgotten path leaks a few milliamps, which is what happened on our breadboard: with its supplies off, the processor was being fed through a serial line that idled high.

## Imaging and processing

Our classifier already runs on the Rockchip RV1106 (G3, the version with 256 MB of memory in the package), so please keep that part. The camera is a bought 25 x 24 mm module, mounted on our board, with a 1080p infrared-sensitive sensor, two-lane MIPI CSI, on a short flat cable to the common 22-pin, 0.5 mm Raspberry Pi connector.

The first usable frame should be captured within 1 s of the trigger. We will grab it from early boot code instead of waiting for Linux, but that only works if the hardware rails come up promptly and in the right order every time. The system must boot from memory soldered to the board. Images go to a removable microSD card, which should be powered only when used.

An always-on supervisor of your choice, separate from the big processor, owns the wake-up decision, time and date to about a minute per season, battery measurement and the power switches. If Linux hangs, the supervisor cuts it off. If the battery falls too low it must refuse to start an event it cannot finish, so a card is never corrupted halfway through a write.

## Seeing warmth, making light

Detection uses a passive infrared element behind a Fresnel lens looking out of the front of the case. We need fox-sized animals at 12 m. A conventional analogue element gives a signal around a millivolt between roughly 0.3 and 10 Hz from a very high impedance; a digital-output element is acceptable if it reaches the distance within the sleep budget. False triggers cost the same energy as real ones, so more than five a night from the electronics alone would be a failure.

The flash is a group of 940 nm LEDs, about 10 W electrical, synchronised with exposure and with an adjustable level. It sits on the same board, around the lens, because the case has only one window. The trouble is amps of LED current and a starting processor on the same board as a millivolt sensor that takes seconds to settle after a disturbance. We also want to retrigger 5 s after an event ends, not half a minute later. The LEDs must be impossible to leave on through a software fault.

## Handling in the field

- battery leads on a locking connector
- microSD reachable when the back is open
- USB-C for firmware loading and bench power, safe with cells fitted
- a debug serial header, one button, one small status LED visible only with the case open

The case is sealed with a desiccant bag, but it will be opened in rain. Expect -20 to +50 °C and condensation. The front opening limits the board to 110 x 80 mm, with camera, infrared element and LEDs facing forward and the card, USB and battery connector on the back or an edge.

Converter arrangement, sequencing, supervisor, flash driver, boot memory and the way signals are cut off between the live and dead parts are yours to choose. Layer count can follow what the processor needs. No radio, no microphone and no solar input in this version.
