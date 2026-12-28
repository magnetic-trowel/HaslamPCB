# Fence pulse monitor with long-range radio, one per paddock

On our cattle station we usually learn that a section of electric fence is dead from the cattle. There are 40 km of it. I want a box on a post in each paddock that watches the shock pulses and tells us which section has a problem, ideally days earlier, when grass starts to load the wire.

Each box has two leads: one clips to the live wire, the other goes to its own short earth stake. The energiser sends one pulse every one to two seconds. A clean fence shows 6 to 9 kV, and an unloaded one near the energiser can pass 10 kV. The edges take microseconds and the whole pulse is usually over within 300 microseconds, the main swing positive and sometimes a negative one after it. I need:

- peak voltage from 1 to 12 kV, within 5 %, holding that accuracy through wet weather
- enough of the waveform to tell a heavily loaded fence from a healthy one, so about a million samples a second for half a millisecond
- an alarm on the air within two minutes when pulses stop or the peak falls below a set level, and an hourly report otherwise.

Whatever connects to the fence must not load it: 10 megohms or more, and only a few picofarads. If any one part in that chain fails short, the rest still has to hold the voltage off the electronics and off whoever is touching the box. Creepage is what worries me most. We get dew, dust and insects, and a tracking path across the board would read as a fence fault before it burned. Coating or partial potting is fine, but not as the only defence.

Second worry: resets. The last units we trialled locked up at random. The earth stake in dry ground is a poor earth, so the whole circuit jumps when the pulse arrives, a few centimetres from a radio and a processor. Missing a pulse is no problem. A hung node costs me half a day's drive, so it must always recover by itself. Lightning near kilometres of wire is routine here; the box should survive a nearby strike, though not a direct hit.

Power is a single AA lithium thionyl chloride cell, 3.6 V, about 2.4 Ah, and it has to last three years. That leaves around 70 microamps average. Those cells deliver current poorly, especially after sitting for months, and the radio wants about 100 mA for up to half a second. It must work when the fence is dead, so don't power it from the pulses.

The radio is LoRa in the 915 MHz band to our existing LoRaWAN gateway, up to 8 km across open country. Our firmware runs on the STM32WL family; keep it. The antenna can be inside the box or on a connector.

The enclosure is a sealed plastic box with room for a 110 x 70 mm board. Fence lead enters at one end; earth lead leaves at the other end along with the antenna. Temperature runs from -10 to 60 °C in the sun. I want a button that makes an LED blink with each pulse for a few minutes, as an installation check, and a small programming header used only with the fence lead off.

How you divide the voltage, catch the pulse and wake the processor is up to you. No solar, no display, no GPS.
