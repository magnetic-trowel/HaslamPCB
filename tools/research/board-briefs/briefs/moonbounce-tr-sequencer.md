# Moonbounce transmit/receive sequencer with relay position proof

**Purpose:** stop masthead preamps burning out. Last one died when PC software re-keyed while a coax relay was sticking.

**Supply:** 13.8 V nominal, 11 to 15 V.

**Key inputs:** any one keys transmit.
- footswitch, closure to ground
- RTS from an RS-232 port
- radio key line, open collector, also low whenever our PTT is on

**Outputs:**
- preamp: 13.8 V, 0.3 A
- three coax relays: 28 V, 250 mA each, held for hours in receive. 28 V made on board
- amplifier key: closure to ground, 50 V 0.5 A
- radio PTT: closure to ground
- ALC hold-off: -5 V, adjustable to -7 V, a few mA

**Relay logic:** released relays isolate the preamp. Each has a tell-tale contact, closing to ground only when fully released.

**Sequence to transmit:** preamp off, relays released, tell-tales closed, amplifier keyed, ALC released and radio keyed. About 50 ms per step, adjustable. Receive reverses it, after a 100 ms tail. Then 2 s minimum before re-keying.

**Faults:** a tell-tale opening in transmit removes drive within 2 ms, then the amplifier. Unpowered, booting, crashed or any masthead wire cut: transmit power must have no path to the preamp. Firmware alone is not accepted as proof.

**Environment:** masthead cable 25 m, beside a 1 kW 144 MHz feeder. RF pickup must not cause a false key or tell-tale.

**Front panel:** state/fault LEDs, abort button.
