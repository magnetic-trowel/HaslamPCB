# 915 MHz mast-top amplifier fed over the coax

**Why.** The 15 m of RG-58 between our club's LoRa repeater and its antenna eats about 10 dB each way, and it can't be replaced. The box goes at the top of the mast, before the antenna. We run under amateur licences, 902 to 928 MHz.

**Transmit.** The radio makes 22 dBm, so roughly 12 dBm reaches you. We want 28 to 30 dBm at the antenna connector, never more, with harmonics at least 50 dB down.

**Receive.** Noise figure 4 dB or better, filter included, with gain to cover the cable. An 850 MHz public safety site 400 m away puts about -20 dBm on our antenna and flattened our last wideband preamp.

**Switching.** There is no control wire. It must sense our transmitter and change over within 100 microseconds, then not chatter mid-packet. The first instant of full drive hits a box still set to receive; that must not hurt it. With power lost, leave a passive path through.

**Power.** 12 V nominal up the same coax, 10.5 to 14 V at the box. The injector is ours. Last time converter switching showed up as sidebands on receive.

**Living up there.** Sealed cast aluminium box, -20 °C to 50 °C air, full sun, nearby lightning. Someone will key it for ten minutes while tuning. N connectors, both on the bottom face.
