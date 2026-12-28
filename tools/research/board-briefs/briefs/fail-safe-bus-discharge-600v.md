# Fail-safe discharge board for a 600 V race car bus

This board empties the DC link of an electric Formula Student car. When the shutdown loop opens, the contactors drop out and the inverter capacitors are left holding up to 600 V. The rules give us five seconds from loop opening to under 60 V, and the contactors may take the first quarter second of that.

The bus capacitance is 500 µF nominal, up to 550 µF with tolerance, so a full discharge is about 100 J. I want to measure under 4 s on the bench with the real capacitors. Three discharges within 15 s must all meet the time. After that it may slow down, but it must be back to full performance within ten minutes of being switched off.

Now the awkward half. If a contactor welds, the bus never falls, and the board sits across a live 600 V pack trying to discharge it. It must survive that indefinitely without damage, smoke or fire, and a fuse in the discharge path is not allowed. A plain resistor quick enough to do the job would be dissipating around 100 W at that point, in a sealed box. So the board has to recognise the situation, or be built so that it does not matter, and settle at a power it can shed for hours. It must never switch itself fully off to protect itself, because then a bus that did later come free would stay charged.

Default state is discharging. The shutdown loop is a 12 V line, 9 to 15 V in practice, that holds the board off while present; it can spare 100 mA. Loop broken, connector out, low-voltage battery dead, high-voltage pack unplugged: in every one of those the board discharges, using nothing but the energy left on the bus. While held off it blocks 600 V plus switching ripple and takes less than 1 mA from the pack.

Connections:

- Bus positive and negative: two screw terminals for ring lugs, on one end.
- Low-voltage side: a small locking connector at the opposite end with the 12 V hold-off, its return, and an isolated open-collector output telling the logger the board is hot or has slowed itself down.
- An on-board lamp, powered from the bus itself, lit whenever more than about 50 V is present.

The high-voltage and low-voltage areas must be marked, galvanically isolated and visibly separate. Scrutineers measure it: 12.7 mm over the board surface, 9.5 mm through air across a slot, or 4 mm under conformal coating. Solder resist does not count as coating, and integrated isolators get no exemption, which rules out many ordinary parts unless we coat. We can coat.

It lives inside the inverter enclosure: sealed, no airflow, 60 °C air, plenty of vibration. The floor is a 3 mm aluminium plate at chassis potential that you may use as a heatsink, provided the insulation is rated for the bus. Space is 120 x 80 mm and 35 mm tall.

I don't want a microcontroller or anything programmable. Whether you use thermistors, a controlled current, switched resistors or some mixture is your call. Tell me which single component failure would leave the bus charged; I would like there to be none. Contactor control, precharge and the car's voltage indicator light are separate boards.
