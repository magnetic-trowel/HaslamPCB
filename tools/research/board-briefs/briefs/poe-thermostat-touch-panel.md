# Wall touch panel, PoE-powered, with a room temperature reading people can trust

**Need:** room control panel for home automation. One Cat 5e cable, no Wi-Fi. Current sample reads 6 °C high and drifts with screen brightness. Fix that.

**Display:** bought-in 4-inch 720 x 720 IPS module with capacitive touch. Two-lane MIPI DSI, 24-bit, 60 Hz, roughly 450 Mbit/s per lane. Touch on I2C. Backlight takes 1 W at full brightness, constant current. One flex connector. Panel make not final: assume a common type and state its pinout.

**Processor:** ESP32-P4 with 32 MB in-package PSRAM (UI already written). Design for the silicon currently sold, ESP32-P4NRW32X; it isn't pin-identical to the first revision.

**Other functions:**
- 10/100 Ethernet
- Speaker, 1 W into 8 ohm, for chimes
- Room temperature and humidity
- USB for programming, reachable with the front off

**Power:** 802.3af only. Expect about 3 W at the jack with the screen bright, 5 W peak with sound. Screen dimmed: below 1.8 W, since that is its state 22 hours a day. 1500 V AC isolation from the cable; users touch the glass and a laptop gets plugged into the USB.

**Temperature:** within 1 °C of a reference thermometer on the same wall, 15 to 30 °C, once settled. Going from dimmed to full brightness may not move the reported value by more than 0.5 °C. Firmware correction may only finish what the hardware starts. Inside the housing we see 15 °C above room.

**Mechanical:** square 86 mm wall-box format. Front housing holds a board of 82 x 82 mm at most, display directly in front of it. Tall parts go rearwards into the wall box: 68 x 68 mm opening, 50 mm deep. Cable arrives through the back or the bottom of the box and is stiff, so a plug can't point straight at the rear wall. Vents possible along bottom and top edges; tell us where.

**Known conflict:** converter, processor and backlight are all heat sources, the sensor needs to be cool, and the isolation barrier takes its own share of the same small square.

**Open:** converter type, PHY, audio amplifier, sensor and its position. If the sensor should sit on a piece that breaks out of the same board, propose it.

**Not wanted:** relays, microphone, camera.
