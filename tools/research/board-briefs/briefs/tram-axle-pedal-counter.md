# Axle counter for a tram track pedal

The box that used to count wheels at the far end of our heritage tram line has died. The mechanical half still works: a sprung pedal beside the rail, pushed down by each wheel flange, moves a magnet towards a sealed reed switch. It needs new electronics. The counts only tell us when to grind and grease the track. No signalling depends on them.

The reed is a bare normally-open contact on 3 m of two-core cable. At 70 km/h it closes for about 5 ms, the pedal finishes bouncing within some 20 ms, and the next axle arrives about 90 ms after the first. At a crawl the closure and the bouncing each stretch to some 200 ms, with axles further apart, and now and then a tram parks on the pedal overnight. One wheel must always be one count, including wheels that arrive while the radio is talking. A parked tram must not flatten the battery.

Log each axle to the nearest millisecond, so I can work out speed from axle spacing, and hold a month of those (a few hundred a day) to read out at the box. Send hourly totals over LoRaWAN at 868 MHz to the depot gateway 2 km away. If the gateway is off, keep a month of totals and send them later. The aerial screws onto the outside of the box.

I want five years from one 3.6 V lithium thionyl chloride cell, down to -20 °C, AA size if it can be done. That leaves about 25 µA average, radio included. This kind of cell goes sluggish after months of microamps, then the transmitter asks for tens of milliamps.

The cable lies beside a rail returning hundreds of amps of traction current, and the rail itself can sit tens of volts away from true earth. Lightning finds the overhead line as well. The box shakes with every tram and will get damp. A film of water across the reed terminals should not look like a wheel or become the biggest load on the battery.

For setting up: a programming header, and a button that makes an LED blink on each count for ten minutes. Processor, radio and reed sensing are up to you.
