# AIS receiver that shares the masthead antenna with a 25 W VHF

Most small sailing boats have one VHF antenna up the mast, and nobody wants to pull a second cable. The last splitter box I fitted went deaf after a season, and on another boat a corroded fuse killed the splitter and took the voice radio with it. That radio is how they call for help.

I want one board that goes between the antenna cable and the marine radio, and receives AIS from the same antenna. Two SO-239 sockets, antenna and radio.

With no power, or with the electronics dead, the radio must still transmit and receive straight through. Powered, I'll accept 1 dB lost on transmit, less if you can, and no more than 2 dB on the radio's receive side.

The radio puts out 25 W anywhere from 156 to 157.5 MHz, and can key up at any moment with no warning and no wire to tell you. It is about 50 V peak on a good antenna, and nearer double with a broken one, which happens. The AIS side has to protect itself in microseconds and be listening again within one AIS slot (27 ms) after the key is released. Masts also collect static and nearby lightning.

Receive both AIS channels, 161.975 and 162.025 MHz, at the same time. No hopping. I'd like -110 dBm at the antenna socket for 20 % packet loss. This board never transmits.

Outputs: NMEA 0183 at 38,400 baud to a chart plotter up to 10 m away, and USB-C to a laptop. Plotters differ in how they ground their inputs, and a laptop on a shore charger is worse, so neither should tie its ground to the boat's.

Supply is the 12 or 24 V house battery, 9 to 32 V, with engine starts, alternator spikes and reversed wires. Under 150 mA at 12 V. Your own power converter is centimetres from a receiver hunting for -110 dBm at 162 MHz, so any hash it makes there is lost range.

LEDs for power, message received and radio transmitting. It lives in a small metal box, damp and salty, -10 to 55 °C. Receiver chips, protection scheme and processor are your choice.
