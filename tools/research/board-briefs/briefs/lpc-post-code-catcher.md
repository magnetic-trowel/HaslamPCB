# Plug-on POST code catcher for LPC-era servers

We keep about sixty older servers running, and too many get scrapped as "dead board" when the last BIOS code would have pointed at a DIMM or a VRM. The night shift needs something to push onto the TPM or debug header, read, and pull off.

It listens to the LPC bus (33 MHz clock, 3.3 V signals) for writes to I/O port 0x80 and shows the current code on two hex digits readable from a metre away. It also keeps the last 500 codes, each stamped with the time since platform reset, and those must survive being unplugged. At the desk, USB-C gives me the list as a serial port.

At the rack it runs from the header's 3.3 V, 150 mA at most; at the desk, from USB. Often USB is live while the server is off or half-powered. Nothing may then leak from us into the server, through supply pin or signals. Propping up a dead rail sends us after the wrong fault.

A healthy machine must boot exactly the same with it fitted, powered or not.

Header pinouts differ by maker; ours are mostly 20-pin at 2.54 mm or 14-pin at 2.0 mm, and some carry 5 V. I must remap without soldering, and a wrong guess shouldn't kill either side.

Thumb-sized, since it stands between DIMMs and heatsinks. Newer 1.8 V eSPI boards are out of scope.
