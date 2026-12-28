# Milliohm meter shield for motor windings and shorted tracks

An ordinary multimeter can't tell me whether one phase of a motor has shorted turns, or which end of a PCB track the short is nearest. I want an Arduino Uno R3 shield that can. It should read from 1 milliohm to 10 ohms using a 100 mA test current and four leads, two carrying the current and two sensing.

At the bottom, 0.1 milliohm is just 10 microvolts. My clips are nickel-plated steel on copper, and one warm from my hand makes more than that by itself. So the board has to cancel that voltage itself in every reading; zeroing it once at the start isn't enough. I care most about comparing phases: the same winding measured twice should agree within 0.5 %, or 0.1 milliohm if that's larger.

Windings also store energy. The big ones are around half a henry, so the reading needs time to settle whenever the current changes. A clip will come off mid-test, and the kick mustn't hurt the shield or the Uno. Five seconds per reading is fine.

Leads are 1 m long and plug into four 4 mm sockets along one edge, clear of the Uno's USB and power jacks. Everything runs from the Uno's 5 V, usually off a USB power bank. Add a header for a small I2C display and a button to start a reading.

Motors will be disconnected and still.
