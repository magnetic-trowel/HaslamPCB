# Kiln controller that notices a stuck relay

An old manual three-zone kiln in a student ceramics studio needs a controller, ordered within three weeks. The hobby controllers we looked at send an alert at best when a relay sticks on or a thermocouple goes intermittent.

The board reads three thermocouples, type S or K, to within 3 °C at 1200 °C, cold junction included. It switches three external solid-state relays (up to 32 V DC input, 25 mA each) and one safety contactor with a 24 V DC, 10 W coil. Three clip-on current transformers show what each zone draws, normally 16 A at 240 V. No mains comes onto the board. A Raspberry Pi sends the firing schedule over USB; the board has its own microcontroller and keeps control if the Pi crashes.

The contactor must drop if a zone draws current when it shouldn't, a thermocouple opens, or a zone passes its set limit. It must also drop, without software's help, if the lid switch opens or the firmware hangs. Only a reset button restores it.

Type S gives about 12 µV per degree up there, and hot brick conducts slightly, so each thermocouple can float at mains potential, not all at the same one. The Pi and its user must be safe.

Power is a 24 V, 1 A supply. The box hangs near the kiln, at up to 50 °C. Budget: about $60 a board.
