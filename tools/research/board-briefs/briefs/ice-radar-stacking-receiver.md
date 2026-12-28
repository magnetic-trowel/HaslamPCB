# Stacking receiver and trigger for a sled-towed ice radar

Interfaces first:

- **Antenna in:** 50 ohm coax from a resistive dipole behind a balun, signals from 5 to 120 MHz.
- **Trigger out:** light pulse on an ST 62.5/125 multimode fibre, 820 nm, up to 50 m. The transmitter (a separate 2 kV pulser on its own battery and sled) fires on the rising edge.
- **Position:** GNSS on the board with an SMA for a powered antenna, plus a two-phase odometer wheel (5 V, open collector) on 3 m of cable.
- **Tablet:** Wi-Fi, for averaged traces and settings. microSD as backup.
- **Power:** 12 V lithium pack, 9 to 15 V, sometimes connected backwards. Under 8 W, so a 10 Ah pack lasts a day in the cold.

The receiver fires the transmitter at 10 kHz and records 20 µs per shot, about 1.7 km of ice. It averages up to 4096 shots in hardware, then sends one trace. I need 12-bit conversion at an effective 2.5 ns sample interval or finer. Interleaving successive shots from a slower converter is fine; it must be a part one can buy. Shot-to-shot timing jitter should stay below 200 ps rms. Gain is set by the operator over roughly 0 to 45 dB.

The direct wave between the antennas arrives first and can reach 20 V peak at the connector for up to half a microsecond. The bed echo behind it is microvolts. The input has to survive that and settle to within 1 mV, referred to the input, 300 ns after it ends, with no tail that looks like a layer.

Averaging lowers random noise by up to 36 dB but does nothing to interference that repeats with the shots. With the input terminated and gain at maximum, a 4096-shot average should show no fixed pattern above 0.3 µV referred to the input. Our previous unit drew beautiful flat "layers" that turned out to be its own electronics, and its GNSS and odometer leads carried noise in too.

It works at -20 °C, starts at -30 °C, and sits in a sealed aluminium case with no airflow. All connectors go on one face. FPGA family, input protection, clocking and supplies are your decisions. Transmitter, antennas and tablet software are out of scope.
