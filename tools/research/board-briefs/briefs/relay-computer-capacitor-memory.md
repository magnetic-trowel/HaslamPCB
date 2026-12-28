# Capacitor memory card for a relay computer, 8 x 16 bits

**Purpose.** Main memory for a home-built 16-bit relay CPU. A microcontroller fakes it today. One card holds 8 words of 16 bits; up to four cards share the backplane.

**Storage.** One capacitor per bit, 128 in total. Charged is 1, empty is 0. Allowed parts: relays, diodes, capacitors, resistors, LEDs. No transistors, no ICs. That is the point of the machine.

**Bus.** 24 V logic. A 1 is a line pulled to +24 V through a relay contact somewhere; a 0 is an open line. Nothing ever pulls low.

- 16 data lines, bidirectional. The card may load each with one relay coil. On a read it must supply 50 mA per line.
- 3 address lines, 1 card-select line, READ, WRITE. Load no more than 10 mA each.
- +24 V, ±10 %, and return. Budget per card 0.6 A averaged over any cycle, not counting what it drives onto the data lines.

**Read.** Address and READ are asserted together, for 100 ms or more. Data valid within 50 ms, held until READ drops. Sensing a cell empties it, so the card must restore the word by itself. At least 50 ms pass before the next cycle.

**Write.** Address, data and WRITE held together for 100 ms. Old contents must not matter: a 0 written over a 1 has to end as a 0. The CPU has no separate clear cycle and I will not add one.

**Retention.** A word left alone for 60 s at 25 °C must still read back correctly. The front panel sweeps all addresses more often than that, and each read counts as a refresh. Contents after power-up are undefined.

**Indicators.** 16 LEDs for the word on the card's sense relays, 8 for the selected word. No LED on the cells: even 2 mA would empty one in a fraction of a second.

**Known failures from the 4-bit prototype.**

1. Electrolytics died within weeks. Coil kick was reverse-charging them. Coils on other cards share the data lines, so do not assume the kick is only local.
2. One word-select contact welded. It was charging a whole word of empty capacitors from the rail in one go.
3. Reading a word of all 1s disturbed a word I had not addressed. I had missed a backwards path through the matrix. Any pattern in any word must leave the other seven alone.
4. Margin. At 21.6 V some sense relays chattered instead of pulling in. Allow for capacitor tolerance and ageing as well as supply.

**Mechanical.** 6U Eurocard, 233.35 x 160 mm, on a DIN 41612 connector, 96-way, male on the card. The backplane is not wired yet, so propose a contact assignment, with enough contacts in parallel for the supply. Nothing taller than 20 mm; slots are 30 mm apart. LEDs along the front edge. Through-hole only. I solder by hand and visitors look at them, so the 8 x 16 array should look like one, with row and bit numbers printed on the board. Two layers.

**Environment.** Living room, 15 to 30 °C. Contacts will cycle a few times a second for hours during demonstrations, so prefer a common long-life signal relay with more than one source.

**Open.** Cell circuit, capacitor type and value, how the address is decoded, how clear, sense and write-back are sequenced, coil voltage of the sense relays, relay count.

**Not included.** Backplane, CPU, power supply, front panel.
