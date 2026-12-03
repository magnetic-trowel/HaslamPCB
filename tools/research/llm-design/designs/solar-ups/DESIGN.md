<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# solar-ups: solar MPPT charger, LiFePO4 battery and 12 V load bus with wall-wart fallback

Scope: what the board does, why each block is what it is, the numbers behind it (from `design.py` calcs) and what
firmware must do. The circuit is `design.py` and `parts.py`; the friction met building it is in FRICTION.md.
Keys: solar UPS, MPPT, BQ24650, LM5175, buck-boost, LM74700, ideal diode, INA226, FireBeetle 2 ESP32-C6,
time-of-use, LiFePO4, wall-wart fallback

## 1. Brief and reading

The user's words are in `design.py` (BRIEF); the requirements are REQ-1..9 in `out/report.md`. Readings that matter:

| Brief | Read as | Why |
|---|---|---|
| "lithium-ion, nominally 13 and some volts" | 4S LiFePO4 with its own BMS (Q-1) | 13.2 V nominal; 3S NMC is 11.1 V and 4S NMC is 14.8 V |
| "regulated maybe 12.1 V" | 12.24 V +/-1.5 % | it must sit above the wall wart (12.0-12.3 V) so the battery carries the load while enabled |
| "fall back to the wall wart" | wall wart -> ideal diode -> load bus, always connected; the battery path regulates above it and is switched off by firmware | no break at changeover: the wall's ideal diode conducts the moment the bus drops |
| "as efficient as possible" | ideal diodes (no Schottkys) on every power path, synchronous converters, DCM at light load, µA-level standing drain | REQ-7 |
| "clock, cheap hours" | FireBeetle 2 ESP32-C6, NTP over Wi-Fi, schedule in firmware | REQ-6 |

## 2. Architecture

```
panel J1 -> U1/Q1 LM74700 ideal diode -> PV_IN -> U2 BQ24650 sync buck (Q2/Q3, L1) -> R2 10 mOhm -> VBAT
battery J2 -> F1 10 A -> BAT_F -> R15 10 mOhm -> VBAT              (U6 INA226 0x40 on R2, U7 0x41 on R15)
VBAT -> U3 LM5175 4-switch buck-boost (Q10-Q13, L2) -> VLOAD 12.24 V -> J3 terminal, J5 barrel
wall J4 -> U5/Q8 LM74700 ideal diode -> VLOAD            (Q14: ESP32 turns it off)
VBAT, wall -> D4/D5 Schottky OR -> VAUX -> U4 TPS62933 -> +3V3 -> M1 FireBeetle 2 ESP32-C6
```

| Block | Choice | Rejected | Reason |
|---|---|---|---|
| MPPT charger | BQ24650: synchronous buck, input-voltage (MPP) regulation, CC/CV, termination, NTC window | CN3767 (solar-small: async, 4 A, fixed 4.2 V/cell) | sync rectification (~98 % calc); charge voltage set by resistors (LiFePO4 14.4 V); MPPSET is a plain 1.2 V comparator input that firmware can trim |
| Load regulator | LM5175 4-switch buck-boost, external FETs | LM5176 (CCM only: poor light-load efficiency); TPS55288 (integrated, unsure on 2 layers, FRICTION F6); a plain buck (dropout below 12.4 V) | the battery spans 11.3-14.6 V around the 12.24 V output, so neither a buck nor a boost covers it; DCM at light load (MODE 49.9 k) |
| Panel reverse/night block | LM74700 + CSD18543 | Schottky (1.6 W at 4 A); none (the battery back-feeds the panel through Q2's body diode, BQ24650 DS 8.3.13) | 0.2 W at 4 A; at night ANODE is ~0 V, so the IC is off |
| Wall fallback | LM74700 ideal diode, with EN under firmware | relay or load switch with a comparator | seamless: no break, no logic needed to fail over; disabling it while on battery stops the wall wart sharing the load (sect. 3) |
| Metering | 2 x INA226 on 10 mOhm shunts | ADC on the ESP32 | coulomb counting for SOC (REQ-5) needs µV offset; the charge shunt is also the BQ24650's sense resistor, so it costs no extra loss |
| Switches | CSD18543Q3A everywhere (8x) | per-position optimum | one BOM line; 60 V, 8.1 mOhm, Qg 11 nC is close to optimal at 300-600 kHz and 4 A |
| Controller | FireBeetle 2 ESP32-C6 (brief) on sockets, back-fed on 3V3 | powering it from its VIN | VIN feeds the module's own LDO and Li-ion charger; back-feeding 3V3 is solar-small's tested arrangement |

## 3. Operating modes

| Mode | BB_OFF | WALL_OFF | Load fed by | Note |
|---|---|---|---|---|
| ESP32 absent, reset or crashed | high (R27) | low (R29) | wall wart | REQ-8 fail-safe: battery output off, charging on with defaults |
| Wall (cheap hours, or SOC low) | high | low | wall wart via Q8 | battery charges from the panel only |
| Battery (expensive hours, SOC > threshold) | low | high | battery via U3 at 12.24 V | Q8 off: its body diode conducts only if VLOAD < wall - 0.6 V, so a 12.0-12.8 V wall wart never shares |
| Battery, wall absent | low | any | battery | the wall's ideal diode blocks back-feed into J4 |
| Battery flat | — | — | wall wart | U3's UVLO stops at VBAT 11.29 V (backstop; firmware stops earlier on SOC) |

Changeover battery -> wall: firmware sets WALL_OFF low first, then BB_OFF high, so Q8 is on before U3 stops. If firmware
dies mid-way, R27/R29 restore the wall mode. If U3 stops by itself (UVLO, hiccup), the bus sags by 0.6 V until Q8's
body diode conducts. The load sees about 11.4-11.9 V for the few ms until firmware notices PGOOD and re-enables U5.

## 4. Numbers (from `out/report.md` calcs)

| Quantity | Value | Limit / note |
|---|---|---|
| Charge voltage, PWM floating / 0 V / 3.3 V | 13.88 / 14.43 / 13.57 V | <= 14.45 V whatever the PWM does (HZ-4) |
| MPP set point, PWM floating / range | 17.16 V / 10.2-21.1 V | 10.7 mV per 10-bit PWM step |
| Charge current | 4.0 A (40 mV / 10 mOhm) | ~58 W into the battery |
| Charger output LC resonance | 14.5 kHz | DS 12-17 kHz |
| Load bus | 12.24 V (11.94 V worst low) | above the wall wart |
| U3 on / off (UVLO) | 12.06 / 11.29 V | backstop to firmware SOC |
| Efficiency, battery -> load at 2 A | ~98.7 % (calc) | optimistic: no core loss, crude gate-drive term; expect 96-97 % |
| Efficiency, panel -> battery at 3 A | ~98.3 % (calc), incl. Q1 | same caveat |
| Standing drain, excluding ESP32 | ~6 mW | LM74700 x2, INA226 x2, dividers, TPS62933 Iq |

## 5. Firmware contract (not written here)

- I2C (IO6 SDA, IO7 SCL, 4.7 k pull-ups): U6 INA226 at 0x40 (charge current on R2, panel voltage on VBUS), U7 at 0x41
  (battery current, positive = discharge; VBAT on VBUS). Program the alert for UV or over-current on IO4.
- MPPT: perturb and observe on U6 power, stepping LEDC duty on IO21 (MPP_PWM, ~20 kHz, two-stage RC to MPPSET).
  Higher duty means a lower panel set point.
- Charge voltage: IO22 (VFB_PWM) trims 13.57-14.43 V. Leave it Hi-Z for 13.88 V.
- IO20 (CHG_OFF) high stops charging. IO1/IO2 read the BQ24650 STAT1/STAT2 (open drain, low active).
- IO18 (BB_OFF) low enables the battery output; IO5 reads its PGOOD. IO19 (WALL_OFF) high disables the wall path,
  following the changeover order in sect. 3.
- IO3 reads TS (battery NTC divider) for a temperature log.
- Time: SNTP; schedule and SOC threshold in NVS.

## 6. Open questions (non-blocking; defaults used)

Q-1 battery chemistry, Q-2 panel Voc, Q-3 wall wart voltage and plug, Q-4 barrel-jack pin mapping, Q-5 battery NTC
(the BQ24650 will not charge without one), Q-6 FireBeetle antenna end. Answers and defaults are in `out/report.md`.
