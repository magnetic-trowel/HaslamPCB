# Leak correlator pod for buried water mains

One board design, built twice per set. Two pods sit on hydrants or valves up to 300 m apart, a leak lies somewhere between, and the pipe noise reaches one before the other. The arrival difference gives the dig position. Users are small rural water co-ops.

**Sequence.** Pair the pods, align time, record 60 s simultaneously, send one pod's record to the other over radio, correlate, show the result on a phone over Bluetooth LE. Under five minutes. Pods need not transmit while recording.

**Timing.** Relative sample timing between pods within 100 us across the whole record, -20 to 50 C, with the two pods at different temperatures. At about 1200 m/s in iron that is 6 cm of position; plastic runs nearer 400 m/s. Method open. GNSS cannot be assumed: some valves are in pits.

**Sensor.** Piezo element in the magnet base, about 1.5 nF, on 10 cm of thin coax. Signals from around ten microvolts to 20 mV. Band 10 Hz to 1.5 kHz; plastic pipe delivers almost nothing above 200 Hz, so the low end matters. Input-referred noise under 1 uV rms over 20 Hz to 1.5 kHz. From 20 Hz up, analog delay mismatch between pods under another 100 us. A hammer blow on the hydrant must not damage the input; recover within one second.

**Radio.** 902-928 MHz, up to 20 dBm, external whip on a bulkhead connector via pigtail. Expect about half a megabyte per record, with one end near ground level.

**Power.** One 18650 lithium-ion cell, USB-C charging at 1 A or less, no charging below freezing. A 10 h working day, and less than 5 % self-drain per month when switched off.

**Interface.** One button, three LEDs, firmware update through USB.

**Mechanical.** Sealed plastic tube, 50 mm bore: board 44 mm wide maximum. Sensor lead enters at the bottom, antenna and USB at the top.

**Watch for.**
- The piezo node is several megohms at 20 Hz. Condensation, cable flexing and supply ripple all look like leak noise.
- Anything periodic that is common to both pods, such as synchronised radio or storage activity, produces a convincing false leak.

Processor, radio, converter and storage are open. Phone app and housing are out of scope.
