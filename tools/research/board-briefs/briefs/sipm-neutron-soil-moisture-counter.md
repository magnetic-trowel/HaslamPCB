# Low-power neutron counter for field soil moisture

Soil moisture over a whole field can be inferred from cosmic-ray neutrons, and boron/zinc-sulphide scintillator tubes do this without helium-3. The published lab electronics draw 5 W; we need to average 100 mW.

- Two tubes, one bare and one in polyethylene. Each holds a MICROFC-60035 silicon photomultiplier on 0.5 m of coax carrying both bias and signal.
- Bias: 28.7 V at 21 °C, following the sensor's 21.5 mV/K breakdown drift, within 0.1 V from -20 to 50 °C. Above 30 V the sensors may be damaged, so no fault may take it there. Each tube has a 10k NTC on its own two wires.
- Pulses: neutrons and gammas reach similar heights, from about 6 mV into 50 ohm. A gamma flash is over within 400 ns; a neutron's tail lasts microseconds. Compare the charge in the first 400 ns with the charge over 4 µs. Ignore spikes under 20 ns.
- Expect only about 6000 neutrons per tube per day, so false counts from the bias converter or radio pickup would ruin the result.
- Log hourly counts, pressure (1 hPa) and humidity to microSD, and report over SDI-12.
- Power: 5 W, 6 V solar panel and one 10 Ah LiFePO4 cell. Must last a week without sun.

Analog gating or fast sampling, and the processor, are yours to choose. We supply tubes and enclosure.
