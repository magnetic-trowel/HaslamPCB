# 4 MB 30-pin SIMM built from modern static RAM

Visitors to our retro computing club are allowed to use the machines: 386 and 486 PCs and a few Macs, including an SE/30 and a IIx. Memory is what fails, and the 30-pin modules we buy second-hand are a lottery. We would like to build our own from parts still in production: one module, 4M by 8 bits, that plugs in where an old fast-page-mode SIMM went and that the machine cannot tell apart.

The awkward part is that the computer thinks it is talking to DRAM. Row and column addresses arrive one after the other on the same eleven lines, marked by the falling edges of RAS and CAS. There is no clock on the connector at all, so everything your logic does has to be timed from those two strobes. We want it to pass as a 70 ns part:

| From | Data valid within |
|---|---|
| RAS falling | 70 ns |
| Column address stable | 35 ns |
| CAS falling | 20 ns |

Page mode must work, with many column accesses inside one RAS. The 30-pin bus shares its data pins between reading and writing, so only early writes need support, but write data may disappear 15 ns after CAS falls. When CAS is high the module must be off the data bus within 20 ns.

Refresh should simply do nothing. That includes CAS-before-RAS refresh, where a careless decoder sees a memory cycle. The IIx holds write enable low while it does this, which upsets ordinary 4 MB modules; ours must neither lose data nor write any.

The only supply is the socket's 5 V, give or take 5 %. Fast SRAM of this size is a 3.3 V part drawing up to about 100 mA, and its inputs will not tolerate 5 V, so there is a level change in both directions inside that 20 ns. A machine may have eight of these plugged in side by side on an old, unterminated bus, with address and strobe lines that ring. A glitch on RAS or CAS that a slow DRAM ignored could look like an extra access to fast logic. Eight data lines switching together on a card with only two ground contacts deserve some thought too.

Mechanically it is the standard card: 88.9 mm wide, 30 gold contacts at 2.54 mm pitch, with the usual notch and latch holes, and about 20 mm tall so it clears the neighbours and the case. The thickness has to be 1.2 mm; 1.6 mm strains the sockets, and those are irreplaceable. Both faces may carry parts, but keep them low, as sockets are closely spaced and some lean the modules over. Please have the contacts hard-gold plated or tell us what we give up without it.

Whether the timing is done in small programmable logic or plain fast gates and latches is up to you. If it is programmable, we need to be able to program it on the finished card. We expect to make 24 for a start, so please check that the RAM can be bought in that quantity; two smaller chips would be fine if they fit.

Leave out parity (we turn the check off), 16 MB versions and any indicator lights.
