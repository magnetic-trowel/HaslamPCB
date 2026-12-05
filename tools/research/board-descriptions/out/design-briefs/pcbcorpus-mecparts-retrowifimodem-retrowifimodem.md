# Retro WiFi Modem rev 0.3: ESP8266 Hayes-style Wi-Fi modem with full RS-232 and sound

Corpus id: `pcbcorpus-mecparts-retrowifimodem-retrowifimodem` · Source: https://github.com/mecparts/RetroWiFiModem @ `93ae395d948b` (GPL-3.0-only) · Evidence: rich

## 1. Goal
A nostalgic Wi-Fi "modem" that lets vintage computers with an RS-232 port reach the Internet using Hayes AT commands
[S]. A Wemos D1 mini (ESP8266) runs the modem firmware; a MAX3237 gives a full set of RS-232 signals on a DE-9F, classic
Hayes-style status LEDs blink on each line, and a DFPlayer Mini plays faux dialing and connect sounds [S]. Success:
reliable serial link with all handshake lines, visible status LEDs and sounds, fitting the author's case [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| RS-232 | bidirectional | TxD, RxD, RTS, CTS, DSR, DTR, DCD, RI | ±5-10 V RS-232 levels, up to 115 kbit/s [I] | DE-9F (IDC DE-9F on 2x5 header, or wired solder-cup) | [S/B] |
| DC power | in | 5 V only, centre positive (9 V destroys the board) | 5 V, ~1.2 A adapter | 2.1 × 5.5 mm barrel jack | [S] |
| Wi-Fi | RF | 2.4 GHz via the D1 mini | — | module antenna | [S] |
| Speaker | out | DFPlayer audio | small speaker | speaker pins [A] | [S/B] |
| Status LEDs | out | Hayes-style indicators | — | 8 LEDs | [S/B] |

## 3. Power
- 5 V input; a separate L4931 3.3 V LDO powers the MAX3237 and 74HC32 because D1 mini clone regulators have little
  spare current [S/B]. Reverse-protection diode on input [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Controller | Wemos D1 mini (ESP8266) footprint | [S] |
| REQ-2 | RS-232 | full control-signal set via MAX3237 on DE-9F | [S] |
| REQ-3 | Sounds | DFPlayer Mini | [S] |
| REQ-4 | Power | 5 V DC, 2.1 mm centre-positive jack | [S] |
| REQ-5 | Mechanics | cutouts for two case columns, holes for 6 standoffs, rear cutout for an IDC DE-9F | [S] |
| REQ-6 | Parts | through-hole where possible; 74HC32 and 74HCT245 in SMD to fit | [S] |

## 5. What we care about (in priority order)
1. Mechanics: case column cutouts, six standoff holes and the DE-9F cutout at the rear edge are fixed by the case [S].
2. ESP8266 antenna on the D1 mini kept clear of copper and over the board edge or a keep-out [I].
3. RS-232 charge pump of the MAX3237 with its capacitors at the chip [I].
4. Audio output from the DFPlayer away from the Wi-Fi module and charge pump [I].

## 6. Constraints
- Board fits the author's case: column cutouts, 6 standoffs, rear connector cutout [S].
- 2 layers, mostly through-hole [B/S].

## 7. Parts
- Required or named by the source: Wemos D1 mini, MAX3237, DFPlayer Mini, 74HC32, 74HCT245, DE-9F, separate 3.3 V regulator [S].
- Used by the reference board (free to change): L4931CZ33 LDO, 2x5 IDC header, horizontal barrel jack [B].

## 8. Open questions and assumptions
- The text mentions MAX3232 in one place and MAX3237 elsewhere; the board uses MAX3237 [S/B].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 100.0 × 66.14 mm, 35 footprints, 66 nets; title "Retro WiFi Modem rev 0.3" [B].
