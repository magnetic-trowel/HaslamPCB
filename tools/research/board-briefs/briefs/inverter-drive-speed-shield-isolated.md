# Uno shield that sets the speed of an inverter drive

A 1.5 kW, 230 V variable-frequency drive on a shop conveyor needs its speed set from an Arduino Uno R3, often with a laptop on its USB port. The drive wants a 0-10 V speed signal and a volt-free contact that closes to run, both isolated from the Uno.

The drive's analogue input is 10 kohm and reads 10 bits, so one count is about 10 mV. I'd like finer steps than that and under 5 mV peak to peak of ripple at the drive's terminals. My breadboard managed the steps, then buried them: the drive's analogue common jumps with every edge of its output stage, at up to 12 kHz, and the little isolated supply added its own hash.

Everything runs from the Uno's 5 V pin, on a USB port good for 500 mA in total. The run input is 24 V logic drawing a few milliamps, so the contact must stay reliable at that level. The cable is 3 m, screened, into screw terminals.

If the sketch goes silent for one second, the contact opens and the speed goes to zero until the sketch deliberately starts again. Remember that a crashed sketch can leave a pin high, or a timer still pulsing. Uploading code or plugging in USB must never bump the motor.

Standard Uno outline, with the USB socket and reset button still usable. Emergency stop is wired separately.
