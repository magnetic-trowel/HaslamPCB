# Antmicro CM4 Baseboard LVDS Adapter: MIPI DSI to LVDS bridge with panel power and backlight driver

Corpus id: `antmicro-cm4-baseboard-lvds-adapter-cm4-lvds-adapter` · Source: https://github.com/antmicro/cm4-baseboard-lvds-adapter @ `4af945ed558e` (Apache-2.0) · Evidence: partial

## 1. Goal
A small plug-in adapter that lets the Antmicro CM4 Baseboard drive an LVDS TFT panel with a touchscreen [S]. It converts
the baseboard's MIPI DSI video into single-link LVDS, generates the panel's bias rails and drives the LED backlight,
and passes the touch controller's I2C through [S]. It is a reference design meant to be adapted to other panels [S].
Success: stable picture with no flicker or noise on the panel, correct panel bias voltages, controllable backlight [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Baseboard connector | in | 4-lane MIPI DSI + clock, I2C, enable/reset/IRQ/dim, 5 V/3.3 V power | D-PHY up to ~1 Gbit/s per lane, 100 Ω differential | 40-pin board-to-board mezzanine plug | [S/B/I] |
| LVDS panel | out | 4 LVDS data pairs + clock, panel bias rails, control (SHLR, UPDN, SELB) | LVDS ~350 mV swing, 100 Ω; up to ~500 Mbit/s per pair | 40-pin 0.5 mm FFC | [B/I] |
| Backlight | out | LED string anode/cathode (+VLED/-VLED) | boosted string voltage (tens of V), tens of mA | via panel FFC | [B/I] |
| Touchscreen | bidirectional | I2C, interrupt, reset | 3.3 V or 1.8 V logic | 10-pin JST SUR | [S/B] |

## 3. Power
- Inputs from the baseboard: +5 V and +3V3 [B/I].
- TFT bias: TPS65150 (boost + positive/negative charge pumps + VCOM buffer) generates the stated 18 V and 9.6 V rails
  and a negative gate rail (-6 V net) from a boosted main rail (+10V5 net) [S/B/I]; boost switching ~750 kHz-1.2 MHz
  (confirm from datasheet) [I].
- 3.9 V and 3.3 V panel logic rails from LDOs (TLV767) [S/B].
- 1.8 V for the DSI bridge core/IO from TLV70018 LDO [B].
- Backlight: MPQ7235 boost LED driver (+VLED/-VLED), PWM dimming from the DIM line [S/B].
- Level shifting between 1.8 V and 3.3 V control/I2C via NTS0104 [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host | Antmicro CM4 Baseboard (fits its display connector) | [S] |
| REQ-2 | Bridge | TI SN65DSI84 MIPI DSI to LVDS | [S] |
| REQ-3 | Touch interface | I2C | [S] |
| REQ-4 | Panel supplies | 18 V, 9.6 V, 3.9 V, 3.3 V | [S] |
| REQ-5 | Backlight | integrated driver | [S] |

## 5. What we care about (in priority order)
1. DSI input and LVDS output differential pairs: 100 Ω, tight intra-pair skew, pair-to-pair matching within each link,
   continuous ground reference, no stubs [I].
2. Switching converters near video: TPS65150 boost (and charge pumps) and the MPQ7235 backlight boost switch at
   hundreds of kHz to ~1 MHz with fast edges; keep their hot loops tight and their switch nodes away from the LVDS
   and DSI pairs [I].
3. High-voltage bias rails: up to ~18 V and a negative rail; spacing to low-voltage logic per voltage, and the backlight
   string voltage (possibly 20-40 V) [I/A].
4. SN65DSI84 decoupling of its 1.8 V supply and its reference clock (DSI clock or external) [I].
5. I2C level translation between 1.8 V bridge and 3.3 V touch/panel domain [B].

## 6. Constraints
- Must fit into the CM4 Baseboard (mating connector and outline fixed by the host) [S].
- Panel FFC and touch connector at board edges [I].
- Designed in KiCad 9 [S].

## 7. Parts
- Required or named by the source: TI SN65DSI84 (Q1 automotive variant) [S].
- Used by the reference board (free to change): TPS65150 TFT bias, MPQ7235 LED backlight driver, TLV767 and TLV70018
  LDOs, NTS0104 level shifter, Molex SlimStack 2×20 plug, Amphenol 40-pin FFC, JST SUR 10-pin [B].

## 8. Open questions and assumptions
- Target panel resolution and LVDS clock (sets lane rate) [A].
- Backlight string voltage and current [A].
- Whether 18 V / 9.6 V / -6 V map to VGH / AVDD / VGL of the chosen panel [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 52.0 × 43.0 mm, 155 footprints, 142 nets; 52 resistors, 47 capacitors, 2 inductors, 6 diodes,
5 LEDs, 8 transistors [B].
