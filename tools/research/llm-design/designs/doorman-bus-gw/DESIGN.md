<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# doorman-bus-gw: ESP32-S3 gateway for a 2-wire TCS/Koch intercom bus

Scope: requirements, architecture, part choices and key numbers of the doorman-bus-gw board, a description-only
end-to-end test of HaslamPCB from the brief `tools/research/board-descriptions/out/design-briefs/pcbcorpus-azoninc-doorman-doorman.md`
(sections 1-8; the reference board was not read). Not here: tool issues -> [FRICTION.md](FRICTION.md); the circuit ->
`design.py`, `parts.py`; checks and calcs -> `out/report.md`.
Keys: doorman-bus-gw, TC:BUS, TCS intercom, Koch, ESP32-S3-WROOM-1, TPS62933, GAQY252G3S, TLV7031, bus transmitter, current limiter

## 1. Requirements

REQ-1..REQ-8 in `design.py` (bus 14-24 V, relay 40 V / 2.5 A isolated, analog input, ESP32-S3-WROOM-1, bus/USB
power diode-ORed, buck away from the receiver and antenna, USB ESD, small board with one pluggable terminal strip and
the antenna at an edge). Facts the brief lacked, with the defaults taken (non-blocking questions Q-1..Q-4, A-1..A-4):

| Gap | Default |
|---|---|
| Bus current budget (brief 8) | 33 mA (PNP limiter, 30-35 mA over Vbe) |
| Transmitter strength, bus supply type | 0.18 A constant-current sink; bus supply assumed current-limited (public TC:BUS descriptions) |
| External supply voltage | 12-24 V DC (the buck's 12.2 V UVLO sits on VIN) |
| Enclosure | no holes, parts <= 10 mm, antenna on the edge opposite the terminal |
| Relay working voltage to our ground | <= 50 V, functional insulation (IPC-2221B B2: 0.6 mm) |
| Working voltages for spacing | bus and external <= 24 V; TVS clamps handle surges |

## 2. Architecture

```
J1.1 BUS_A -> D1 (SMAJ28CA to GND) -> D2 SS210 -> BUS_P -+-> R10/R11 fast divider BUS_DIV -> IO1 (ADC) + U3 IN+
                                                         +-> R12/R13 + C11 (94 ms) BUS_REF -> U3 IN-  => BUS_RX (IO9)
                                                         +-> Q2 BCP56 + R6 12 Ohm: 0.18 A sink, IO10 (BUS_TX)
                                                         +-> R4/Q3/Q4 33 mA limiter -> D3 -+
USB-C VBUS -> D4 ------------------------------------------------------------------------+-> VIN (C3 220 uF, D6)
J1.7 EXT_PWR -> D5 ----------------------------------------------------------------------+
VIN -> U1 TPS62933 (500 kHz, EN UVLO 12.2 V on / 7.1 V off, or VBUS present via R3) -> +3V3 -> U2 ESP32-S3
IO11 -> R30 -> U6 GAQY252G3S LED; contacts J1.3/J1.4 (own domain RLY)
```

1. **Receiver with its own reference.** The bus idles anywhere from 14 to 24 V, so a fixed threshold fails on some
   installations. U3 compares the bus (x 12/162, 11 us) with its own 94 ms average (x 10/160): a pulse more than 16 %
   below the average reads as 0 (`rx_threshold` 0.844), R9 adds 37 mV hysteresis. IO1 also samples BUS_DIV for
   analog decoding in firmware.
2. **Transmitter cannot short the bus.** Q2 is a constant-current sink, (3.3 V - Ib R7 - Vbe) / R6 = 0.18 A, not a
   switch; R8 holds it off while IO10 floats at reset. On a current-limited bus it dissipates ~0.9 W during a 2-6 ms
   pulse; only a stiff 24 V source would push it to ~4 W (Q-2).
3. **Our draw does not look like a telegram.** The supply path is limited to 33 mA; Wi-Fi bursts come from C3. The
   largest step we cause is ~35 mA x (assumed) 10 Ohm source = 2.5 % of a 14 V bus, under the 16 % threshold.
4. **Start-up on a limited source.** Without UVLO the buck would start at 3.8 V and the ESP32's boot draw would hold
   VIN there with Q3 dissipating ~0.7 W indefinitely. EN starts the buck at 12.2 V and stops it at 7.1 V; R3 from
   VBUS lifts EN to 3.9 V on USB alone (`en_usb_only`), max 4.8 V with both (EN abs max 6 V).
5. **Isolation.** U6's contacts form their own root domain; `d.barrier(LV, RLY)` writes 0.6 mm spacing; J1's 3.5 mm
   pitch carries both domains (rated 300 V).

## 3. Part choices

| Part | Why | Note |
|---|---|---|
| TPS62933 (not the brief's AP63203WU) | AP63203WU and -Q: 0 in stock at JLC (2026-12-05); TPS62933 is carded (solar-small), 30 V, precision EN for the UVLO | extended |
| ESP32-S3-WROOM-1-N8R2 | 85 C variant; the best-stocked N16R8 is a 65 C part (DS Table 1-1) | custom footprint: courtyard = module body |
| GAQY252G3S | the brief's relay; 60 V, 2.5 A at 25 C only (1.3 A at 80 C, DS p.4) | HZ-3 |
| KF2EDGR-3.5-9P | pluggable (brief 6); no 2.54 mm pluggable 9-pole in JLC stock | 31.5 mm long |
| SS210 x 4 | basic, 100 V: a reversed 24 V external supply with the bus up puts 48 V across D5 | |
| BCP53/BCP56 SOT-223 | 0.78 W start-up (Q3), ~0.9 W pulses (Q2) | rating.power warnings at 52/60 % |

## 4. Accepted build warnings

| Warning | Reason |
|---|---|
| `rating.current` U6 2.5 A of 2.5 A | REQ-2 asks 2.5 A; door openers are pulsed; HZ-3 states the derating |
| `calc.limit` ssr_pout_max | same: continuous 2.5 A only for a typical part at 25 C |
| `rating.power` Q3 52 %, Q2 60 % | both are pulse loads (0.16 s at start-up; 2-6 ms pulses), SOT-223 on copper |
| `layout.density` | the declared 56 x 58 mm is the size search's start shape only |
