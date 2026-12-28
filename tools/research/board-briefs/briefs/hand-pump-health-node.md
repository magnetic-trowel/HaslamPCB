# Hand-pump condition monitor for a steel pump head

A village hand pump of the India Mark II type rarely fails overnight. Its seals wear, delivery drops, and one day people walk to the river. This board sits in the pump head and sends one short report a day, so a mechanic can go while the pump still works.

A pump in good order delivers about 0.4 L per stroke and 0.8 m³ an hour, which is some 33 strokes a minute, ten hours a day at busy sites. Three quantities matter:

1. Strokes, each one counted, including the first after a long rest.
2. Strokes until water first appears, against the time since last use. A 50 m rising main holds around 40 L, so a pump that has leaked dry overnight needs about 100 strokes. This is our measure of worn seals, because the tank in the head drains through the spout whatever the pipe is doing.
3. Water height in that tank during pumping, over a 120 mm span, resolved to 2 mm at ten readings a second. We turn height into litres.

The housing replaces the steel inspection cover. It is a sealed polycarbonate moulding with a tongue that reaches down inside the front wall into the tank. It takes a straight board 35 mm wide, up to 200 mm long and 10 mm thick with parts. Water is sensed through the 3 mm tongue wall by electrodes on the board itself.

Expect only a picofarad or two per electrode. A film of condensation, or the sheet left behind as the level falls, must not read as a column. The borehole water is conductive and connected to the pump and earth, while your board floats on its battery, so consider the return path of the measurement. Readings must hold from 5 to 55 °C without field calibration.

The radio is a certified cellular module with LTE-M, NB-IoT and 2G fallback, since many districts have only 2G. It is surrounded by steel on all sides but the front. At the top the cover bulges 25 mm proud of the casting, and the antenna has to work from there, on the board or on a short cable. The bands that matter are 800, 900 and 1800 MHz. Its transmissions must not appear as water.

Power is a single bobbin-type D-size lithium thionyl chloride cell, 3.6 V and nominally 19 Ah, on a short lead, for five years. Assume 13 Ah is really available in that heat. Allow 20 µA asleep and 200 µA on average while pumping, which leaves about 4 mAh a day for the radio. The difficulty is current: a 2G transmitter takes 2 A in bursts and averages about 250 mA for up to 20 s, whereas this cell is rated for roughly 200 mA and sags when first loaded after sitting. Something must stand between them, without leaking away what it saves or ageing out at 55 °C.

If the network is missing, keep 60 days of figures and back off rather than emptying the cell. A magnet held to the cover starts a test report, and an LED visible through it shows the mechanic success or failure.

The handle bangs its stops all day, so heavy parts need thought. We will pot the board after test; tell us what must stay clear. Processor, SIM format, sensing method, number of electrodes and motion sensor are open.
