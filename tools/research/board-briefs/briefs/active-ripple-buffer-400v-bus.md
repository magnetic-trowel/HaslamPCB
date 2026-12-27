# Film-capacitor stand-in for the bulk electrolytics on a 400 V bus

Three big electrolytics sit behind the PFC stage in each of my 1 kW power supplies, in a ceiling void that stays at 60 °C all summer. They dry out every couple of years; the rest runs for ever, and the maker is long gone. I want a board that takes their place and contains no electrolytics anywhere.

It connects to the bus with two wires where the old capacitors were. The bus averages 400 V, with excursions to 440 V when load is dropped, where the PFC's own trip steps in. At 1 kW on 50 Hz mains, about 3.2 J has to be absorbed and returned every 10 ms. Doing that passively with 20 V peak to peak of ripple takes 400 µF, far too much film to fit, so it has to be active. I want 20 V peak to peak or less at full load, on 50 or 60 Hz, and total losses under 12 W, since the heat stays in the void.

Things that will bite:

- The PFC's slow voltage loop watches the same bus. The buffer must cancel the twice-mains ripple without arguing with it over the average, including while the load climbs from 200 W to 1 kW over a second or so.
- With the electrolytics gone, the PFC's switching ripple current, about 2 A RMS at 65 kHz, also lands on this board.
- At power-up the capacitors must not make a bang.
- If it fails or gets too hot, it must drop out without shorting the bus and open an isolated contact (24 V, 20 mA) that inhibits the PFC. Without the buffer, the bus would swing wildly within one mains cycle.

It has to power itself from the bus; there is no other supply. Everything sits at mains potential, so clearances matter, and it should bleed itself below 50 V within two minutes of switch-off, with an LED while it is live.

It must fit 160 x 100 mm and 55 mm high, and can bolt to the aluminium lid for cooling. Topology, switches, controller and frequency are yours. I know hold-up during mains dips goes away; my loads don't mind.
