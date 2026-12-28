# Airborne power converter for a tethered drone, 400 V in, 48 V out

Our tethered camera drone sits at 100 m all shift, and its airborne converter needs replacing. The present one browns out the autopilot when the tether trips, and its hash travels down the cable and wipes out our GPS.

The ground supply gives 400 V DC, floating. The tether pair is about 10.6 ohms round trip, so expect 340 to 420 V. The load is 1 kW all day and 1.4 kW for 3 seconds: 21 A and 29 A. The motors accept 40 to 52 V.

A 12S lithium pack rides along, 50.4 V full. It must not feed the bus or be charged while the tether is healthy. If the tether dies at full load it has to take over without the bus dropping under 40 V. Give the autopilot one 3.3 V "on battery" signal.

People handle the airframe while it is live, so the 48 V side needs reinforced isolation from the tether.

Everything, heatsink included, must weigh under 350 g and fit in 160 x 90 x 35 mm. I want 95 % efficiency at 1 kW. Rotor wash carries off the remaining 50 W in flight; on the pad there is no air and it may be 45 °C, so it must protect itself there. Tether in at one end, bus and battery at the other.
