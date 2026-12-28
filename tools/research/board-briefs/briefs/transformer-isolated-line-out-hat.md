# Isolated balanced line output for a Raspberry Pi 4

A church plays its announcements and music from a Raspberry Pi 4 in the vestry. The sound desk is 30 m away over installed microphone multicore. The Pi's supply and the desk are on different mains circuits, and everything tried so far hums.

I need a HAT+ with a stereo I2S DAC and two balanced outputs, each isolated by its own audio transformer. No copper path, shield included, may join the Pi's ground to the desk.

- Nominal level +4 dBu into 10 kΩ, with digital full scale at +14 dBu.
- 40 Hz to 15 kHz within 1 dB; distortion below 0.5 % at 50 Hz and +4 dBu.
- Noise at least 85 dB below nominal level, with the Pi busy on Wi-Fi.
- Someone will switch on 48 V phantom power on those channels. That must do no damage.

Power is the Pi's own 5 V pin; allow 300 mA. That rail is noisy and low for the output swing. Small transformers pick up fields from switching circuits, including the Pi's regulators right below, and they distort easily in the bass.

No thump at power-up or shutdown. It must be recognised at boot through its ID EEPROM and use a driver already in Raspberry Pi OS.

The XLR plugs are on the box panel, on short leads. Leave the Pi's own connectors usable.
