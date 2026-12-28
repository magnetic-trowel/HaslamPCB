# Boost power tracker for our solar race car

In a 3000 km solar road race the battery is limited to about 3 kWh, so the car lives off its array. We need one tracker board, built six times: four in the car and two spares. This is a university team.

Each tracker handles a string of 88 silicon cells. In sun it works at 48 to 56 V and just under 6 A, about 300 W. A cold open-circuit string reaches 70 V, and a bright cloud edge can push the current to 7.5 A for a few seconds. The output goes to the 30-cell lithium-ion pack, 90 to 126 V, shared with the other three trackers and the motor controller.

Two numbers decide whether we are proud of it: efficiency and mass. We want at least 98.5 % from string to pack at 300 W, and we would love 99 %. At least 97.5 % at 60 W matters too, for haze and late afternoons. The bare board, including the inductor and any heat spreader, should stay under 150 g. These fight each other, so please tell us what you traded. It sits under the array skin with no useful airflow at up to 60 °C.

The event we fear is the battery contactor opening at full sun. The pack vanishes, the string keeps pushing 300 W, and the output climbs in well under a millisecond. The tracker must hold it below 140 V without waiting for software, survive repeatedly, and resume when the pack returns. At night the pack must not feed back into the array, nor lose more than 1 mA per tracker.

The students write the tracking firmware and need trustworthy voltage and current readings on both sides, 1 % after calibration. Our last attempt had readings that jumped whenever power rose, which we traced to ringing at the switching node.

All four trackers report over one 500 kbit/s CAN bus, about 5 m long, powered from the car's 12 V system. That wiring must be isolated from the pack.

Switch technology, frequency, inductor and microcontroller are yours to choose. Use locking connectors we can undo at the roadside, array and pack at opposite ends. Hand-winding an inductor is fine.
