# Ace-2019 ACE3NOKB: Jupiter Ace re-design on a Z84C015 with colour video, without on-board keyboard

Corpus id: `pcbcorpus-flypie-ace-2019-ace3nokb` · Source: https://github.com/flypie/Ace-2019 @ `c3d76f6973a3` (GPL-3.0-only) · Evidence: partial

## 1. Goal
A modernised Jupiter Ace home computer: a Z84C015 (Z80 with on-chip CTC, SIO and PIO) replaces the original CPU,
a PS/2 keyboard replaces the built-in keyboard (this variant has no keyboard on the board), and a colour video section
generates the display [S/B]. Users are retro-computing enthusiasts [I]. Success: runs Jupiter Ace software with stable
composite video, audio/tape in and out, and serial/parallel I/O [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Power | in | unregulated DC (+9V) | ~9 V [B/I] | jack / header [A] | [B] |
| Video | out | composite video with sync (VIDEO, RAWVIDEO) | ~1 Vpp into 75 Ω [I] | header/RCA [A] | [B] |
| Tape / audio | in/out | EAR, AUDIO_IN | audio level | header [A] | [B] |
| Serial ×2 | bidirectional | SIO channels A/B (TxD, RxD, RTS, CTS, DTR, DCD) | 5 V TTL | 2×5/2×6 headers | [B] |
| Parallel I/O | bidirectional | PIO ports A and B with handshake | 5 V TTL | 2×6 headers | [B] |
| Keyboard | in | PS/2 or external keyboard interface | 5 V | header | [S/B] |
| Expansion | bidirectional | CPU bus signals (BUSRQ, WAIT, INT, NMI) | 5 V TTL | header [A] | [B] |

## 3. Power
- +9 V input → LM7805 linear regulator → VCC 5 V for all logic [B]. Dissipation (9-5 V) × load (~0.5 A) ≈ 2 W in the
  TO-220 regulator [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | CPU | Z84C015 or clone | [S] |
| REQ-2 | Keyboard | PS/2 instead of the built-in keyboard | [S] |
| REQ-3 | Video | colour video card | [S] |
| REQ-4 | Memory map | ROM (128 KB flash), screen RAM, font RAM/ROM, upper ROM select, 2 × 32 K RAM, 2 × 2 K video RAM | [B] |

## 5. What we care about (in priority order)
1. Video timing: pixel shift register, character/font addressing and sync generation from a 6.5536 MHz clock;
   clean clock distribution and a quiet analog video output stage [B/I].
2. Bus loading and decoding: 16-bit address and 8-bit data shared by CPU, video and memories with arbitration
   (VDGHASPRIORITY, WAIT) [B/I].
3. Regulator heat in the TO-220 LM7805 [I].
4. Decoupling of every logic IC on a two-layer board [I].

## 6. Constraints
- Two-layer, through-hole era construction [B/I].

## 7. Parts
- Required or named by the source: Z84C015 or clone [S].
- Used by the reference board (free to change): Z80 CPU in a PLCC-44 socket, SST39SF010A 128 KB flash (PLCC-32
  socket), 2× IS62C256AL 32 K SRAM, 2× IDT6116 2 K SRAM (video/font), 5× 74LS367 buffers, 74ALS166 shift register,
  2× 74HCT4040 counters, 74ACT11/74AHCT32/74AHCT1G02 glue logic, LM7805 (TO-220), 6.5536 MHz crystal, pin headers
  [B].

## 8. Open questions and assumptions
- The CPU footprint is a PLCC-44 socket labelled Z80CPU, while the nets carry Z84C015 CTC/SIO/PIO signals and the
  Z84C015 has no PLCC-44 package; which CPU (or adapter) fits is unclear [A]. Video standard (PAL) inferred from the
  50 Hz sync net [I].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 165.1 × 114.3 mm, 148 footprints, 307 nets; 43 resistors, 22 capacitors, 14 diodes [B].
