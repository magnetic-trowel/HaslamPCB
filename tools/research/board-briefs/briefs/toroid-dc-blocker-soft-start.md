# Mains DC blocker and soft start for a 1 kVA toroid

The cheap soft-start board in my power amplifier has burnt out. Also, the 1 kVA toroid growls whenever the mains carries a bit of DC. One board, between the fused, switched inlet and the transformer primary.

Mains is 207 to 253 V, 50 Hz. Full load is 4.4 A; most evenings it's under 1 A. Blocking 0.5 V of DC up to a quarter load is enough; above that it may stop, but must carry full load all day at 45 °C inside the case.

Switch-on current should stay below 15 A peak. The amplifier has 20,000 µF on each ±60 V rail to charge; when the limiter drops out, about 0.3 s later, a second surge up to 25 A is fine. The old relay was still pulled in after a supply flicker, and the fuse went. If the mains vanishes for 150 ms or more, the next start must be soft. If the relay never pulls in, nothing may catch fire.

Low-voltage electrolytics in series with the mains worry me, and they hate heat. If the transformer shorts, the blocker must survive until the 6.3 A slow ceramic fuse clears (1.5 kA from the wall).

Through-hole parts I can replace, screw terminals, no microcontroller. The case is earthed; the old board's mounting screws sat too near live copper. Nothing should stay charged at the plug pins.
