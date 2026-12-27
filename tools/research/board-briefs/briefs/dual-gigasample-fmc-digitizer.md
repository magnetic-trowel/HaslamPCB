# Two-channel 1 GSPS FMC digitizer that starts up the same way every time

This mezzanine goes on a Zynq UltraScale+ carrier in a small radio telescope backend. Each card digitises two antenna signals at 1 GSPS, and up to eight cards, on separate carriers, have to behave as one instrument. The correlator can calibrate out a fixed delay between cards. It cannot calibrate out one that changes at every power cycle, as our present cards do.

Four coax connectors on the front panel: two signal inputs, a 10 MHz reference (sine, 0 to +10 dBm) and a sync pulse. All are 50 ohm. Reference and sync reach every card through equal cables; the sync is a logic pulse once a second, 1.6 to 3.3 V into 50 ohm, launched from the same 10 MHz.

The signal band is 5 to 450 MHz, flat within 1.5 dB, with DC blocked because the coax sometimes carries mast amplifier bias (up to 15 V, hot-plugged). Full scale anywhere from +5 to +10 dBm is fine, since there is plenty of gain ahead of the card. I'd rather have a passive input than an amplifier that sets the distortion. Isolation between the two channels should be 70 dB at 200 MHz, because leakage looks exactly like a correlated source.

The converter should be a dual 14- or 16-bit part with a JESD204B subclass 1 output, using four lanes at up to 10 Gb/s. With a clean 10 MHz applied I want at least 64 dBFS SNR for a 450 MHz tone near full scale. At that frequency the whole error budget is time: 200 fs of total jitter already limits you to 65 dB, and the converter's own aperture jitter uses up part of that. The distributed 10 MHz is good close to the carrier and poor far from it.

The FPGA needs its transceiver reference clock and its own SYSREF from the same clock source as the converter. Across fifty power cycles at constant temperature:

- link latency must not change by even one sample;
- the sampling instant relative to the incoming 10 MHz must repeat within 100 ps;
- a card brought up an hour after the others must land on the same alignment.

It must also run alone on the bench from an onboard reference, with nothing on the clock inputs.

It is a single-width VITA 57.1 module with the high-pin-count connector, 10 mm stacking, and the usual front-panel, standoff and component-height rules. The carrier supplies 12 V at 1 A, 3.3 V at 3 A and an adjustable rail set to 1.8 V, and the standard caps the module at 10 W in total. Control lines are 1.8 V logic. Fit the identification EEPROM that the carrier reads before it enables the adjustable rail.

Those supplies come from switchers a few centimetres away, and the 3.3 V can be as low as 3.14 V at the connector. A switching spur on the clock supply appears as sidebands on every astronomical line we record. The converter and clock chips will together shed something like 5 W, in about 1 m/s of 40 °C air. The converter temperature must be readable.

Choice of converter, clock chip, input network, power tree and layer count is yours. Give me somewhere to measure the sampling clock with a phase noise analyser. FPGA code is not part of the job.
