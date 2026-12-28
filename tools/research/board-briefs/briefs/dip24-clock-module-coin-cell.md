# Replacement for potted DIP-24 real-time clock modules

**Problem.** 486 boards, workstations and industrial PCs use a DS12887-type clock module with a lithium cell potted inside. Cell dies, setup is lost, many machines will not boot. Need a plug-in replacement with a cell the owner can change.

**Clock chip.** bq3285 in wide SO-24, from our own stock. We fit it by hand; the assembler does the rest. DS12885 in the same package must also work.

**Host interface.** Original module pinout, 24-pin DIP, 0.6 inch row spacing. 5 V multiplexed address/data bus. Pins that are absent on the original must not connect to the host: on the bare chip some of those positions are crystal and battery. Pins must suit an ordinary DIP socket without spreading its contacts.

**Options, set by solder jumper.**
- RAM-clear input to pin 21, or left open. Some boards wire that pin to something else.
- Bus mode strapped to Intel or Motorola for hosts that leave pin 1 floating. Default: follow the host.

**Battery.**
- CR1225, 3 V, about 48 mAh, in a holder. Change it without a soldering iron. Settings must survive a change made with the host powered.
- 8 years minimum with the host never switched on. Chip takes up to 0.5 µA, which leaves under 0.2 µA for everything else, including leakage into a dead motherboard.
- Primary cell: no single failed part may let the 5 V supply charge it.
- The chip's own battery-valid flag must still tell the truth, so setup screens report a flat cell.

**Accuracy.** Within 1 minute a month at room temperature. The crystal is a 6 pF type and has to share this outline with the battery and a 5 V bus. Stray capacitance, bus edges and flux residue at that node all show up as clock error or a clock that stops.

**Size.** Outline no larger than 34 x 19 mm. Total height above the host socket 9.5 mm maximum, cell fitted: expansion cards pass directly over it. Pin 1 end and cell polarity obvious from the top.

**Cost.** Two layers. Repair-shop product, tens at a time.

**Not needed.** EISA variants with extra RAM, rechargeable cells, any firmware.

**Open.** Chip above or below the board, holder type, pin type, charge-blocking method.
