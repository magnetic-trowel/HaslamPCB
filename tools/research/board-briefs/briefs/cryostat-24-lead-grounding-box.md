# 24-lead grounding and filter box for a dilution refrigerator

We cool gated nanostructures that a volt of static can kill, and one sample may represent months of work. This passive board sits between the cryostat's 24-pin plug and our instruments.

**Connections**
- Cryostat: panel-mounted 24-pin Fischer socket
- Instruments: 24 panel BNCs, one per lead
- Signals: ±10 V, 10 mA maximum, DC and lock-in up to 200 Hz, samples up to 100 kΩ

**Switching**
- One hand control per lead: grounded, connected or floating
- Between grounded and connected the lead must never be open, even for a millisecond. A charged BNC cable must meet ground before it meets the sample.
- Floating only by deliberate choice, never on the way to another state

**Electrical**
- Filter in every line: at least 40 dB from 100 MHz to 1 GHz in 50 Ω
- Under 1 nF to ground and 300 Ω in series per lead, for lock-in phase
- Leakage under 1 nA at 10 V, protection parts included

**Mechanical**
- Die-cast aluminium box
- Inside it, the instrument side must be shielded from the cryostat side. RF that slips around a filter warms the electrons as if the filter were missing.
- Instrument grounds differ from the cryostat's by tens of millivolts; throwing one switch must not pass that on to other leads.

Box size, switch type, filter and panel arrangement are open.
