# YUIOP29RE: 29-key macropad with rotary encoder, RP2040, OLED and RGB LEDs

Corpus id: `pcbcorpus-koron-yuiop-yuiop29re` · Source: https://github.com/koron/yuiop @ `b458d732ee97` (MIT) · Evidence: thin

## 1. Goal
One of KoRoN's experimental YUIOP keyboards; this variant is not described upstream [S]. From its name and parts it is
a square macropad (likely 29 keys) with a rotary encoder, an RP2040 breakout as controller, a 128x32 SSD1306 OLED,
addressable LEDs, USB-C and a TRRS jack for linking [B/I]. Success: all keys and the encoder register, LEDs and OLED
work [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | USB HID, 5 V power | USB 2.0 full speed, 90 Ω diff | USB-C receptacle | [B] |
| Key matrix | in | 6 columns × 5 rows with diodes | 3.3 V | key-switch footprints [A] | [B] |
| Rotary encoder | in | RE1_A/B | 3.3 V | encoder | [B] |
| OLED | out | 128x32 SSD1306 on I2C | 3.3 V | 4-pin | [B] |
| RGB LEDs | out | addressable LED chain, level-shifted 3.3 → 5 V | 5 V, 800 kHz | — | [B] |
| TRRS | bidirectional | second I2C / link to another unit [A] | — | MJ-4PP-9 jack | [B] |
| SWD, UART0 | bidirectional | debug | 3.3 V | JST SH 3-pin | [B] |

## 3. Power
- 5 V from USB; 3.3 V from the RP2040 breakout [B/I]. LED chain current at 5 V can reach hundreds of mA [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Controller | RP2040 breakout | [B] |
| REQ-2 | Display | SSD1306 128x32 OLED | [B] |

## 5. What we care about (in priority order)
1. Mechanics: key grid at 19.05 mm pitch, encoder, OLED and case mounting [I].
2. LED supply: 5 V current to the LED chain; data line level-shifted (transistor) [B/I].
3. USB pair 90 Ω [I].

## 6. Constraints
- Square outline [B]; 2 layers [B].

## 7. Parts
- Used by the reference board (free to change): RP2040 breakout module, SSD1306 OLED, MJ-4PP-9 TRRS jack, XKB U262 USB-C,
  59 diodes [B].

## 8. Open questions and assumptions
- Exact key count and LED count [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 116.5 × 116.5 mm, 123 footprints, 108 nets [B].
