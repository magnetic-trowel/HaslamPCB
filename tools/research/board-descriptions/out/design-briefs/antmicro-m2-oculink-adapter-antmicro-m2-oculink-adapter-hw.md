# Antmicro M.2 to OCuLink adapter: M-key card exposing PCIe x4 on an OCuLink connector

Corpus id: `antmicro-m2-oculink-adapter-antmicro-m2-oculink-adapter-hw` · Source: https://github.com/antmicro/m2-oculink-adapter @ `067f60727046` (Apache-2.0) · Evidence: partial

## 1. Goal
A passive adapter card that plugs into an M.2 M-key PCIe slot and brings its four PCIe lanes out to an OCuLink
connector, so remote PCIe devices can be attached by cable [S]. It targets Antmicro's Jetson Orin Baseboard [S].
Success: PCIe x4 links train at the host's rate (Gen3/Gen4 class [I]) through the adapter and cable without errors.

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| M.2 edge, PCIe TX0-3 / RX0-3 | bidirectional | 4 PCIe lanes | 8-16 GT/s, 85 Ω differential | M.2 M-key edge | [S/B/I] |
| M.2 edge, REFCLK± | in | 100 MHz PCIe reference clock | HCSL, 85-100 Ω diff | M.2 edge | [B/I] |
| PERST#, WAKE#, CPRSNT# | mixed | sideband reset, wake, cable-present | 3.3 V open drain | M.2 edge / OCuLink | [B] |
| OCuLink | bidirectional | PCIe x4 + REFCLK + sideband to cable | as above | Amphenol G14A421211112HR | [S] |
| +3V3 | in | M.2 3.3 V for pull-ups | small current | M.2 edge | [B] |

## 3. Power
- Only +3V3 from the M.2 slot, used for sideband pull-ups; no converters [B/I]. Power for the remote device is not
  carried [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host interface | M.2 M-key, PCIe x4 | [S] |
| REQ-2 | Mechanical sizes | 2280, 2260 and 2242 hole positions supported | [S] |
| REQ-3 | Output connector | OCuLink x4, Amphenol G14A421211112HR | [S] |
| REQ-4 | Lanes exposed | 4 | [S] |

## 5. What we care about (in priority order)
1. PCIe differential pairs: 85 Ω differential impedance, intra-pair skew matched tightly (few ps), lanes short and
   direct from edge to OCuLink with minimal vias; AC coupling capacitors only where the PCIe spec places them (TX side,
   usually on the host) [I].
2. Reference clock pair: 100 MHz HCSL, matched and isolated from the lanes [I].
3. Continuous ground reference under all pairs; ground vias beside each layer change [I].
4. Sideband: PERST#, WAKE#, CPRSNT# with pull-ups/series resistors (13 resistors on the reference) [B].

## 6. Constraints
- M.2 card outline 22 mm wide, M-key edge per the M.2 specification; mounting notch at 42/60/80 mm [S/I].
- Card thickness per M.2 (0.8 mm nominal) [I].

## 7. Parts
- Required or named by the source: M.2 M-key edge; Amphenol G14A421211112HR OCuLink connector [S].
- Used by the reference board (free to change): 13 resistors, 4 capacitors [B].

## 8. Open questions and assumptions
- Target PCIe generation (sets loss budget and skew limits) [A].
- Whether the REFCLK passes through series resistors (named nets suggest an _R copy) [B/A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 22.0 × 80.0 mm, 25 footprints, 58 nets [B].
