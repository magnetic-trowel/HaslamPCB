# Ceiling panel that finds our tool trolleys by Bluetooth angle

About an hour a week goes on looking for torque wrenches, test sets and trolleys in our aviation college's training workshop, so a group of staff and students wants to build a locating system. Each item gets a small Bluetooth 5.1 tag. A panel on the ceiling measures the direction the tag's signal comes from, and since we know the ceiling height, direction gives position. We track equipment only, never people.

The board you'd design is the panel, and the board is also the antenna: twelve elements printed on it in a flat array, switched one after another into a single Bluetooth direction-finding receiver. The students have already started firmware on the Nordic nRF52833, so please use that.

Our ceiling is 4 m up and the tags ride at about 1 m. We'd like the angle right to 5 degrees anywhere up to 60 degrees off straight down. That puts a tag within about 30 cm underneath the panel and about a metre at the edge, good enough to send someone to the right bay. Tags lie at any orientation, so an array that only hears one polarisation will go deaf to some of them.

What shapes it, as far as we understand:

- The panel must work across 2,402 to 2,480 MHz. Elements have to sit no more than half a wavelength apart, about 60 mm at the top channel, or two directions look the same. At that spacing they also disturb one another.
- The extra tone on each packet lasts at most 160 µs and is sampled in 1 or 2 µs slots. We want every element visited at least three times in one packet, with the switches settled before each sample.
- All the angle information is phase. In ordinary board material a millimetre of extra track is around 5 degrees of it, and leakage from the elements that are supposed to be off looks just the same as a real shift.

We can calibrate out errors that stay put, and we'd do it once per panel on a turntable. We can't calibrate out errors that move with temperature, or with whoever last touched the cable. We'd also like a practical way to check each element's path on the bench before the panel goes up.

Board material varies from batch to batch by enough to move a narrow antenna right off the band, so please choose a type with margin for that and tell us what material you assumed.

Each panel hangs on one four-wire cable carrying 24 V DC and RS-485, up to 100 m, with as many as eight panels on the run. A panel should need less than 1 W. It reports angles for about 25 tags twice a second; raw samples are only for calibration. We need a debug header for programming and a way to set each panel's address without a computer.

The panel goes 20 mm below a steel-grid suspended ceiling, behind a flat plastic cover, indoors at 10 to 35 °C. The antenna side faces down with nothing tall on it, so put the cable connector and electronics on the back. About 200 x 150 mm is what we pictured, and 220 x 180 mm is the most the cover will take. Element type, array shape, switching arrangement and layer count are your decisions. The tags and the mapping software are ours.
