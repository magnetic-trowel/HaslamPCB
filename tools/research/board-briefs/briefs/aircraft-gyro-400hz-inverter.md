# Battery to 36 V three-phase, 400 Hz supply for a jet-age artificial horizon

The attitude gyro and two horizon indicators from a Soviet fighter still work, and visitors to our aviation museum love watching them follow the airframe as it is tilted by hand. At the moment the set needs a borrowed rotary converter that is louder than the exhibit. I want a quiet board under the display that runs the set from a 24 V lead-acid battery, with a charger left connected on open days.

**What the instruments take**

| Output | Load |
|---|---|
| 36 V RMS between phases, 400 Hz, three wires, no neutral | up to 2 A per phase with both indicators, plus 0.4 A when the correction switch is fitted |
| 27 V DC | up to 1.25 A |

So about 150 VA of AC and 34 W of DC, with the battery anywhere between 21 and 29.5 V. The 27 V therefore sits inside the battery range. The cables to the instruments are about 3 m.

The outputs should be proper sine waves. The rotor motor is old, sealed and impossible to replace, and harmonics only heat it. I'd like total distortion under 5 %, phases matched within 2 %, and the voltage within 5 % of 36 V from one indicator to full load. The peak between phases is 51 V, more than twice the flat battery, so something has to step up. I'd rather not carry three transformers.

Starting is the awkward part. The gyro unit weighs 7 kg and its rotor is a heavy flywheel; from rest the motor looks close to a short circuit. I have no published starting current. Please hold each phase to an adjustable limit, no more than 5 A, and bring the rotor up gently over a minute or two. Tripping on overcurrent and retrying is not a start.

Losing one phase must be noticed within a second or so, whether from a broken wire or a failed transistor. The motor would carry on, badly, and cook. On any fault, take the drive off all three phases together, show which phase it was, and stay off until someone presses reset. Then remember the flywheel: it coasts for many minutes and the unit must not be moved. A "still turning" lamp should stay lit for an adjustable time after any stop, and pressing start during that time must not slam the drive into a moving rotor.

Controls are a start button, a stop button and a few lamps on wires to the front panel, plus one relay contact for the room's fault indicator. A service USB port for settings and measured volts and amps would help. An emergency stop has to kill the drive without relying on software.

Also protect against a reversed battery, and shut down before the battery is ruined. The board sits in a ventilated wooden plinth at up to 35 °C with no fan, so tell me where the heat goes; it can bolt to a 200 x 150 mm aluminium plate, finned if need be. The indicators follow the gyro through small 400 Hz signals in the same cable bundle, so switching residue on the outputs may show as a trembling horizon.

The aircraft's PT-125 converter, which would draw another 8 A of DC, is not part of this. Controller, switching frequency, filter design and step-up method are for you to decide.
