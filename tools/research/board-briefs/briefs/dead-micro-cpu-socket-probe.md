# A plug-in stand-in for the 6502, Z80 and 6809

The home micros from around 1980 that reach our club's repair table mostly show a blank screen, and the trouble is always the same: until the processor can run code, the machine can't tell you what is wrong with it. I want a probe that replaces the processor. You pull the 40-pin chip, plug the board into its socket, connect a laptop by USB, and then test RAM, checksum the ROMs, poke the I/O chips, set breakpoints and single-step, all without the machine having to work.

One board has to cover the NMOS 6502 and 65C02 (to 2 MHz), the Z80 (4 MHz) and both the 6809 and 6809E (to 2 MHz). I have open-source cores for all of them that need roughly 5,500 logic cells and 25 KB of block RAM, so there is an FPGA in this. An open toolchain would be nice. Each processor can be its own configuration image stored on the board.

What makes a universal version awkward is the pinout:

| CPU | +5 V | Ground |
|---|---|---|
| 6502 | 8 | 1, 21 |
| Z80 | 11 | 29 |
| 6809 / 6809E | 7 | 1 |

On WDC's 65C02 pin 1 is an output, and each supply pin above is an address, data or control pin on some other chip. Volunteers will set the personality wrong now and then. A wrong setting must not hurt the machine or the probe, and the board should notice it before it drives anything. The ground it chooses also has to be a good one, because sixteen address lines can switch at once and all of that current comes back through one or two old socket contacts.

A few more things I know about these machines:

- The buses are 5 V, partly TTL and partly CMOS. A friend's bus card with auto-direction level translators was hopelessly unreliable, so please have direction controlled explicitly.
- The clock is only a few MHz, but modern drivers have nanosecond edges and there is no termination anywhere. Ringing on a strobe line looks like an extra write.
- The plain 6809 has its oscillator on the chip, with a 4 or 8 MHz crystal in the machine wired straight across two of its pins. The probe has to give that machine a clock too.
- Some machines rely on the processor to refresh their dynamic RAM, so stopping at a breakpoint can't mean a silent bus.

Assume the machine is faulty. Any line may be stuck to 5 V or ground, or held by a dead chip that never lets go, and the probe should survive that indefinitely and preferably report which pin. Some of these computers also have +12 V and -5 V rails, so a brief touch of either on a signal pin shouldn't destroy the board. The probe runs from the laptop's USB port, 500 mA at most. It must not feed power into a machine that is switched off, and the reverse applies when the laptop is unplugged. It should measure the machine's own 5 V.

Mechanically, pins on the underside go into the DIP socket, and I'll stack spare sockets to gain height over nearby capacitors. Neighbouring chips are close, so stay within 30 mm width around the socket and 100 mm length overall, with USB at one short end. Mark pin 1 so nobody can miss it.
