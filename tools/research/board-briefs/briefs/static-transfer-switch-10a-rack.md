# Static transfer switch, 230 V 10 A, for single-corded network gear

Our switches and routers have one power cord each. I want them fed from the utility (A) and, when that fails, from the UPS (B), without a reboot. I've timed the supplies: they survive 20 ms without mains, no longer. Relay boxes were too slow, so switch with semiconductors.

Both inputs are 230 V +/-10 %, 50 or 60 Hz, each behind its own 10 A breaker. The UPS does not follow the utility's phase, so the two can be at any angle. The neutrals are common here; switch the line only.

The load is anything from one idle switch at 0.1 A to a full 10 A, all rectifier-input supplies, and they can gulp 100 A for a few milliseconds when power returns. Sags below about 80 % count as failures too; brief notches don't. Once A has been good for ten seconds or so, go back to it.

What worries me is joining the two sources. No transfer may ever do it. If a power device fails shorted, separate them promptly and raise the alarm; the rack may go dark in that case.

I need lamps for active source and fault, and a volt-free alarm contact for our low-voltage monitoring.

It goes in a 1U tray at 45 °C, no fan, nothing above 35 mm, screw terminals along the rear edge. The aluminium base can serve as heatsink. We won't certify it, but space it as if we would.
