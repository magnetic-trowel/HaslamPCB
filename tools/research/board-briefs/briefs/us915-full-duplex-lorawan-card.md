# Full-duplex US915 LoRaWAN concentrator card

On one utility's LoRaWAN network the gateway sends almost as much as it receives (load switching, meter commands, acknowledgements), and an ordinary gateway is deaf whenever it transmits. We need a concentrator card that keeps receiving on all its uplink channels while its own transmitter runs at full power. First build is 20 cards.

## Interfaces

- **Host:** Raspberry Pi 4 through its 40-pin header: SPI, I2C and a few GPIO lines. Card and Pi have separate supplies and may come up in either order; neither may power the other through the signals.
- **TX and RX:** two separate 50 ohm coaxial connectors to an external cavity duplexer. The antenna connects to the duplexer, never to this card. Use a connector a technician can mate in a cabinet, not a snap-on type rated for thirty cycles.
- **Power:** 12 V nominal from the cabinet supply, 10.5 to 14 V, on a locking connector. The supply also feeds a modem and is not clean. No battery. Whole card under 10 W while transmitting.
- **Indicators:** power, transmit and receive, visible at the connector edge.

## Radio

Uplink is any eight 125 kHz channels of one US915 sub-band plus its 500 kHz channel, anywhere in 902 to 915 MHz. Downlink is one 500 kHz channel in 923 to 928 MHz. The nearest pair is just over 8 MHz apart.

The duplexer loses 2.5 dB each way and gives 80 dB between its TX and RX ports. We want:

| At the antenna port of the duplexer | Target |
|---|---|
| Transmit power | +27 dBm, adjustable down to +14 dBm |
| Sensitivity, SF12, 125 kHz | -140 dBm or better |
| Sensitivity lost while transmitting at full power | under 1 dB |

The last row is the reason for the project.

## Software

We run Semtech's open SX1302 HAL and packet forwarder, in the branch that supports US915 full duplex, and we don't want to maintain a fork. That means an SX1302 baseband and two SX1257 radios, with the PA gain set by the DAC that branch already drives over I2C and the board temperature sensor it reads. We know Semtech has published a reference design. Borrow from it, but its authors say the matching values are placeholders and the current draw is high. We will supply the Semtech chips if your assembler doesn't stock them.

## Where we expect trouble

The card's own transmitter is the interferer, and there are three ways in. First, anything that couples TX to RX on the board bypasses the duplexer, so the card has to be tighter than 80 dB from the transmit connector to the receive connector. Second, the SX1257's broadband noise is only about 128 dB per hertz below its carrier at 10 MHz offset. Amplified to our power, that noise lands in the uplink band, and after the duplexer it sits less than 10 dB under the receiver's own floor. Third, both radios and the baseband share one 32 MHz clock, and the PA's current steps with every packet. Whatever that does to the shared supplies or to the clock shows up in the receivers.

The PA also makes a few watts of heat within centimetres of the clock and the low-noise amplifier. Downlinks at low spreading factors can run back to back for minutes, so design for continuous transmission.

FCC spectral density at SF7 has almost no margin on the published design, and transmit harmonics need to stay well inside the limits with a duplexer whose rejection above 1 GHz we don't control. We need a practical way to measure and trim the transmit and receive chains separately on the first boards.

## Environment and size

It lives in a sealed outdoor cabinet, no fan: -30 to +65 °C air inside. Heat can go to an aluminium plate the card is bolted to. Both RF connectors and the power inlet belong on one edge, and the Pi connection on the opposite edge. Anything up to 120 x 100 mm fits. Four layers preferred, six if you can justify it.

PA, low-noise amplifier, filters, clock source, supply arrangement and shielding are your choice. So is how the filtering is split along each chain. GNSS timing, listen-before-talk, the duplexer and a USB version are out of scope.
