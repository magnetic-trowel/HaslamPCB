# MNT Reform 2 trackball board: USB pointing-device module for the Reform laptop

Corpus id: `reform-reform-reform2-trackball2` · Source: https://source.mnt.re/reform/reform.git @ `9dcb9a8df504` (CERN-OHL-S-2.0) · Evidence: thin

## 1. Goal
The upstream text only names the parent product, the MNT Reform open-source portable computer [S]. From the file name
and USB tag, this board is the Reform 2 trackball module: a small USB HID device under the laptop's palm rest that
reads an optical motion sensor under a trackball and a row of mouse buttons, and reports to the main board over
USB [I]. Success: smooth pointer tracking, reliable buttons, USB enumeration [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB to main board | bidirectional | HID device link and 5 V power | USB 2.0 full speed, 90 Ω diff | internal cable connector [A] | [B/I] |
| Ball sensor | in | optical motion sensor under the ball | SPI to MCU [A] | sensor footprint with lens | [I] |
| Buttons | in | mouse buttons | — | key switches [A] | [I] |

## 3. Power
- 5 V from the USB link, regulated to 3.3 V for MCU and sensor [I/A]. Load tens of mA [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host interface | USB HID to the Reform main board | [I] |
| REQ-2 | Mechanics | fits the Reform 2 case and trackball holder | [I] |

## 5. What we care about (in priority order)
1. Mechanics: sensor position under the ball and button positions are fixed by the case and the trackball cup [I].
2. USB 2.0 pair to the MCU (90 Ω diff), with ESD at the connector [I].
3. Sensor supply: optical sensors want a clean supply and decoupling at the part [I].

## 6. Constraints
- Shape and mounting set by the Reform 2 enclosure [I].

## 7. Parts
- Not stated by the source; the board file was not summarised beyond counts [A].

## 8. Open questions and assumptions
- MCU, sensor part and button count are unknown from the packet; confirm from the schematic [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 87.2 × 59.0 mm, 67 footprints, 64 nets [B].
