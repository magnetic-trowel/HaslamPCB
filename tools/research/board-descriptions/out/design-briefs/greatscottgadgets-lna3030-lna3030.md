# Great Scott Gadgets LNA3030: in-line SMA low-noise amplifier with SAW filter

Corpus id: `greatscottgadgets-lna3030-lna3030` · Source: https://github.com/greatscottgadgets/LNA3030 @ `1774ced0f414` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
A tiny in-line RF module that sits in an SMA cable run (e.g. between an antenna and an SDR receiver) and adds
low-noise gain plus band filtering with a SAW filter [S]. One PCB serves several sub-GHz bands (315, 433, 868 MHz) by
changing the SAW filter and matching parts [S]. It fits inside a Crystek SMA-KIT-1.5MF in-line housing [S]. Success:
low noise figure and useful gain in the chosen band, strong out-of-band rejection, stable (no oscillation) [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| RF in | in | antenna signal | sub-GHz band, small signal, 50 Ω | SMA (housing kit) | [S/I] |
| RF out | out | amplified, filtered signal; likely also carries DC bias power (bias-tee) from the receiver | 50 Ω | SMA (housing kit) | [S/I] |

## 3. Power
- Single VCC net; the module is most likely powered by DC bias on the RF line (bias tee from e.g. HackRF antenna
  power, 3.3-5 V) [I/A]. Diodes on board suggest protection/ORing [B/I].
- Two RF switches (SWITCH parts) suggest a bypass path when unpowered [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Bands (by population) | 314-315 MHz, 430-435 MHz, 868-870 MHz | [S] |
| REQ-2 | SAW filter footprint | standard 3.0 × 3.0 mm DCC6C | [S] |
| REQ-3 | Housing | Crystek SMA-KIT-1.5MF | [S] |
| REQ-4 | Stackup | JLC7628 4-layer, 0.8 mm thick | [S] |

## 5. What we care about (in priority order)
1. RF path impedance: 50 Ω from SMA through switches, LNA, SAW and matching networks; trace width set by the stated
   0.8 mm JLC7628 stackup (grounded coplanar on the outer layer to the first inner ground) [S/I].
2. Noise figure: losses before the LNA add directly to noise figure; the input path must be short and low loss [I].
3. Stability and isolation: input and output of the LNA and SAW must not couple (gain loop); continuous ground and
   ground vias along the RF path [I].
4. Bias/DC decoupling: VCC feed via inductor chokes, decoupled so RF does not leak into the supply [I].

## 6. Constraints
- Board must fit inside the Crystek SMA-KIT-1.5MF housing, with the SMA contacts at both ends [S].
- 4-layer, 0.8 mm JLC7628 stackup [S].

## 7. Parts
- Required or named by the source: SAW filters B39321B3722U410 / B39431B3710U410 / SF2415E; inductors HK1005 series;
  capacitors GCM155 series per band [S].
- Used by the reference board (free to change): LNA IC, two RF switches, 3 diodes, 4 inductors, 11 capacitors [B].

## 8. Open questions and assumptions
- LNA part, gain and noise figure [A].
- Supply method and voltage (bias tee assumed) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 11.74 × 8.72 mm, 25 footprints, 17 nets; only GND and VCC named [B].
