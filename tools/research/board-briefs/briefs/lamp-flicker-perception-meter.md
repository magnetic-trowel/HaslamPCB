# Handheld flicker meter for lighting complaints

Interfaces and limits first, since the enclosure and sensor are already chosen.

| Item | Requirement |
|---|---|
| Light sensor | BPW21R photodiode (typically 9 nA per lux) under a diffuser, soldered at the top end |
| Illuminance | 5 to 50,000 lux average |
| Bandwidth | DC to 20 kHz, flat within 5 % on every range |
| Sampling | 50,000 samples a second, 16 bits, unbroken for three minutes |
| Storage | microSD card, raw waveform (18 MB per recording) |
| Display | small backlit colour module on a connector, plus three buttons |
| Power | one lithium cell, 8 hours of use, charged by USB-C |
| Data | card contents readable over the same USB port |
| Board | 120 x 55 mm at most; USB and card slot on the bottom edge |

Our facility managers get reports of headaches under certain lamps. Cheap meters give percent flicker, which says little about what people perceive. This one must record for three minutes and then show average lux, modulation depth, the short-term flicker indicator (PstLM) and the stroboscopic visibility measure (SVM). A dim corridor and a bright shop window should give equally trustworthy answers.

The meter must not measure itself. Under steady, battery-powered light, at any level in the range, it should report PstLM below 0.2 and SVM below 0.05. The backlight, the card's write bursts and the voltage converters are all capable of producing exactly the slow or fast ripple we are looking for, electrically or as stray light. LED drivers that ripple above 30 kHz must not show up as slower flicker in the record. Hum from nearby mains wiring lands at the same frequencies as real lamp flicker.

Five lux is 45 nA at best, less through the diffuser, so the front end needs several gain ranges. On the most sensitive one, a picofarad or two of stray capacitance is enough to lose the 20 kHz, and the photodiode itself brings around a nanofarad. A hard-dimmed lamp may be fully on for a tenth of the time, with peaks ten times the average; pick a range that avoids clipping, warn if clipping occurs, and never change range mid-recording.

Absolute lux within 5 % after one calibration is enough. Processor, converter and range scheme are open.
