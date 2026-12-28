# Pulsed resistance reader for experimental memory cells

Reading a resistive memory cell can rewrite it. The students at our probe station make such cells and need to read them unchanged, which means 200 mV at most and only for 5 µs. I've nursed the present home-made reader for two years and would like to retire it.

The cells run from 60 ohm to 200 kohm, so the current is anywhere from 3.3 mA down to 1 µA. I want positive pulses settable from 50 to 200 mV, edges around 50 ns, and a settled reading taken inside the same pulse. At 200 mV, 1 % of reading from 1 to 50 kohm and 3 % out at the ends would do. I can null the leads against a short and check it on known resistors every morning. Repeat rate is up to 1 kHz.

The old box has four gain ranges picked by analogue switches, and its faults are all there. On the top range it reads differently on a warm afternoon, because the tens of nanoamps leaking through a switch are a real slice of a microamp. On the bottom range the switch resistance adds itself to the answer. And each pulse edge shoves a spike through the few picofarads across the probes, many times bigger than the cell current, so the top range is still recovering when it should be measuring. When someone cured that by speeding it up, the bottom range oscillated.

The other rule is absolute: the cell never sees more than 220 mV, either polarity. That includes plugging in, unplugging, changing range, a wrong range guess and a crashed PC. One stray kick rewrites a week's work.

Drive and sense go to the probe station on two 30 cm coax cables, BNC at my end. Add a 3.3 V trigger input and a trigger output, also BNC. Power and data both come over one USB-C cable from the lab PC, whose 5 V is filthy. The students use Python, so a plain serial port is fine, reporting resistance, range used, an overload flag and the raw samples.

How many ranges, how they're switched, and whether you sample once or many times per pulse is up to you.
