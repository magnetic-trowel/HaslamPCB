# One-board electronic shifter for a converted 11-speed rear derailleur

An ordinary 11-speed mechanical derailleur turns wireless if a motor can take the place of its cable. For our school bike workshop, students have machined an aluminium knuckle that replaces the cable anchor and holds a small brushed gearmotor, a worm drive and a lithium cell. What we lack is the board. We'll build ten, and they'll be ridden in the rain.

**The job.** A handlebar button (separate, already working, Bluetooth LE) says up or down. The board moves the chain one cog and stops. Neighbouring cogs are a little under 4 mm apart, and I'd like the whole thing, button press to motor stopped, inside 250 ms. The jockey wheel has to return to each gear's stored position within about 0.1 mm, from either direction. We calibrate every gear by hand on the stand, so repeatability matters and absolute accuracy doesn't. The worm holds position with the motor off.

**The motor.** It is the 6 V micro metal type. Straight from the cell it takes about 0.25 A light, 0.5 A in a loaded shift and 1.2 A stalled. It must run both ways, and a jammed chain or a kicked derailleur must not cook the motor or strip the worm.

**Position.** The output pivot turns through about 60 degrees over the whole cassette, which makes 0.1 mm about 0.15 degrees. We can glue a small magnet to the end of that pivot, facing the board. You may sense elsewhere, but it has to know its gear after the battery has been flat. The motor has strong magnets of its own and sits about 10 mm from the pivot. Our breadboard version read a different angle whenever the motor was pulling, and hunted around the target.

**Battery.** One 300 mAh lithium-polymer cell with a thermistor lead. A charge should cover 40 hours of riding at about 60 shifts an hour. Parked for three months, the board should use no more than a tenth of the charge, and it has to wake without anyone opening it. We ride down to -5 °C. A cold, half-empty cell sags badly at the moment a loaded shift pulls the most current, and our prototype rebooted halfway between two cogs. When charge is nearly gone, I want it to keep back enough energy for one last move to a middle gear.

**Charging.** The knuckle is sealed, so 5 V comes in through two gold contacts on the outside, from a magnetic lead on a USB charger. Two or three hours is fine. Those contacts will be wet with road salt, and someday someone will attach the lead backwards or short them with a key. Don't charge the cell below freezing.

**Fitting it in.** The space is 30 x 22 mm with rounded corners, 6 mm deep in total. The pivot magnet faces one side of the board near one end. Everything around it is aluminium except a printed plastic cap along one long edge, so the radio has to see out through that. The handlebar is only 1.5 m away, but with a wet rider between.

Students write the firmware and know the nRF52, so please keep to that family, bare chip or module. We need programming pads reachable before the cap goes on, one small LED that shines through the cap, and wire pads for motor and cell. Parts on both sides are fine, as are four layers. We'll coat the finished board.
