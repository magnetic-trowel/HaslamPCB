# Board for an in-line fibre meter that reads upstream bursts

My in-line PON meter died and the model is discontinued. I want a new board for the old case and optics. It goes between a customer's fibre and their terminal and shows light levels in both directions without cutting service.

A 5 % tap and wavelength filters already feed three pigtailed InGaAs photodiodes. Expected photocurrents, tap loss included:

- 1490 nm downstream, steady: 35 nA to 40 µA
- 1550 nm video, steady: 3 µA to 400 µA
- 1310 nm upstream, in bursts: 3 µA to 200 µA

Upstream is the hard one. The terminal transmits only in its assigned slots, so an average reads many dB low. I want the power during each burst; they last 1 to 125 µs and may be milliseconds apart. Shorter ones should be ignored. The light inside a burst is 1.2 Gb/s data; I want its mean.

Accuracy: 0.5 dB on all channels after calibration, from -10 to 45 °C. A strong channel, the display or the power converter must not move the weak 1490 reading.

Power is a 2000 mAh lithium-ion cell charged from USB-C, for 8 hours of use. I need a small display, three buttons, and a pass/fail light with stored limits for each service. Board limit 80 x 60 mm, photodiode leads at one short end.

Receiver type and microcontroller are up to you.
