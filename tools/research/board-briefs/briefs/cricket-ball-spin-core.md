# Balanced sensor core for a cricket training ball

We are adding electronics to a cricket ball for bowling coaches. After each delivery a tablet should show spin rate, spin axis, bounce time and impact strength. The ball must still fly and bounce normally.

The board is round, 22 mm across at most. With its cell and charging coil it is potted in hard epoxy as a 30 mm sphere at the ball's centre.

- Spin up to 50 revolutions per second, within 3 %. Ordinary gyros saturate far below that.
- Spin axis within 10 degrees, relative to a mark we align with the seam.
- Impact magnitude to at least 400 g, flagged when the sensor clips. Bounce time to 1 ms.
- Survive bat strikes of about 5,000 g for a millisecond. Few sensors are rated for that, so state the risk.
- Record two seconds, then send over Bluetooth Low Energy once the ball stops. Range 20 m on grass. Hold 100 unsent deliveries.
- Four hours of play per charge; three months' shelf life from half charge.
- Overnight charging through 21 mm of cork and leather; we build the cradle to suit your receiver.

Balance is hard: the core's centre of mass must sit within 0.5 mm of the ball's. At top spin an accelerometer 1 mm off axis already reads 10 g. The epoxy will also detune the antenna.

We program before potting and update by radio afterwards.
