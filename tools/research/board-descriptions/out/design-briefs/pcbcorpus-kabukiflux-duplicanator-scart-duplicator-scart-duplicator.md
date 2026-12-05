# Duplicanator: SCART RGB video splitter that drives two outputs from one input

Corpus id: `pcbcorpus-kabukiflux-duplicanator-scart-duplicator-scart-duplicator` · Source: https://github.com/KabukiFlux/Duplicanator-Scart-Duplicator @ `6ba5ec0b55c7` (MIT) · Evidence: rich

## 1. Goal
A low-cost splitter for retro gaming: the analog RGB + composite-sync video from a console on one SCART input is
buffered and copied to two SCART outputs, so the same picture goes to a CRT and a capture card (for streaming), or to
two CRTs for two-player light-gun games [S]. Built around the TI THS7374 video amplifier reference design [S]. Success:
both outputs show a clean, full-level picture on 75 Ω loads [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| SCART input | in | R, G, B, CSYNC, switching (pin 8/16), audio L/R | RGB 0.7 Vpp, sync ~0.3 V into 75 Ω; SD bandwidth ~6-9 MHz | SCART female (solder pads) | [S/B] |
| SCART output 1, 2 | out | buffered R, G, B, CSYNC; switching and audio passed through | 75 Ω back-terminated, each driving 75 Ω | 2× SCART female | [S/B] |
| USB-C | in | 5 V power only | 5 V, ~100-200 mA [I] | USB-C (power-only) | [S/B] |

## 3. Power
- 5 V from a USB-C power supply; no regulator [S/B]. USB-C sink needs 5.1 kΩ CC pull-downs [I].
- THS7374 4-channel SD video amplifier at 5 V (6 dB gain, filter selectable) [B/I].
- Switching voltage (SCART pin 8 / RGB select) is passed from the source, not generated [S].
- No power LED [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Inputs / outputs | 1 SCART in, 2 SCART out | [S] |
| REQ-2 | Signals duplicated | analog RGB + sync | [S] |
| REQ-3 | Amplifier | TI THS7374 reference design | [S] |
| REQ-4 | Power | 5 V via USB-C | [S] |
| REQ-5 | Audio | not processed (pass-through) | [S] |

## 5. What we care about (in priority order)
1. Video signal path: each channel is 75 Ω in, 6 dB gain, then a 75 Ω series resistor per output (two outputs per
   amplifier channel, or one channel per output) so each terminated load sees the correct 0.7 V; keep the four
   channels matched in length to avoid colour skew and crosstalk between R, G, B [I].
2. Supply quality: noisy USB supplies show up as picture noise (stated); local decoupling and bulk at the
   amplifier [S/I].
3. Ground: video and audio grounds (AUDIO_GND separate) to the SCART shells [B/I].
4. Input termination and AC/DC coupling per the THS7374 datasheet (DC-coupled input with internal bias is typical)
   [I].

## 6. Constraints
- Three SCART connectors determine the board size; footprints are solder pads [B].
- 2-layer, hobby-grade build designed in a livestream [S/B].

## 7. Parts
- Required or named by the source: THS7374, SCART connectors, USB-C [S].
- Used by the reference board (free to change): THS7374IPWR, 3× SCART solder pads, USB-C 10-pin power receptacle,
  18 resistors, 16 capacitors, 1 diode [B].

## 8. Open questions and assumptions
- Whether one amplifier channel drives both outputs (needs ~37.5 Ω total load) or a second amplifier is expected
  [A]; the reference uses one THS7374 (4 channels: R, G, B, sync).

## 9. Reference board (withhold for a description-only test)
2 copper layers, 70.0 × 81.0 mm, 42 footprints, 61 nets; title "Duplicanator SCART duplicator" v1.01, KabukiFlux [B].
