# Bicycle valve-cap tyre pressure sender

**Purpose.** A screw-on cap for tubeless mountain and gravel tyres that broadcasts pressure and temperature to a phone or a Bluetooth bike computer. The rider should see a slow leak well before the rim touches. Finished cap under 5 g and no more than 17 mm across.

**Measurement.** Tyres run at 1.2 to 3.0 bar gauge. We need 0.03 bar accuracy after calibration and 0.01 bar resolution. Seating a tyre can put 6 bar on the sensor, which must survive. An absolute sensor is fine; the receiving app corrects for altitude. Tyre air reaches the sensor through a port in the moulding, which seals with a small O-ring against the board or the sensor itself. Expect water vapour and the odd droplet of latex sealant at that port.

**Behaviour.** Asleep when parked, awake within 10 s of the wheel turning, then one Bluetooth LE advertisement every 2 s. The phone may be 5 m away. Dropped packets are fine, ten silent seconds are not.

**Power.** One CR1225, about 50 mAh, replaceable by the rider. It should last a year at 400 riding hours, down to -10 °C. Aim for 2 µA or less asleep. A cell this small is weak when cold, and its voltage sags badly under a radio's peak current.

**Board.** Round, 14 mm at most, parts on both sides if needed. The cell covers nearly the whole of one face. Firmware exists for Nordic nRF52 and nRF54 parts, so choose from those. We program and test on a pogo-pin fixture; there is no connector.

**Things we learned from the first samples**

- At 70 km/h the cap sees about 75 g, steadily, directed towards the rim. Cell contact was lost on descents.
- The same load pins a 16 g accelerometer at full scale, so firmware that looked for changing readings decided the bike was parked.
- The antenna worked on the bench and lost most of its range once the cell was in and the cap was on a brass valve among steel spokes. Please leave us a way to retune it in the final housing.

Antenna type, pressure sensor, motion detection and cell contact are open. Moulding, valve adapters and app are handled elsewhere.
