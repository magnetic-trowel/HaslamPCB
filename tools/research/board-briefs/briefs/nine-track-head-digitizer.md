# Raw nine-channel digitizer for half-inch computer tape heads

A cabinet of 1970s nine-track tapes has to be read before our student group loses the tape drive at the end of term. Software decodes them best from the raw waveform, so we need a board that records all nine tracks straight from the read head to a laptop.

The head has nine floating windings, inductance unknown, on a 300 mm cable that passes the reel motors and ends in loose twisted pairs. Good tapes give tens of millivolts peak to peak, faded ones perhaps 2 mV. The fastest signal is 80 kHz (1600 BPI phase-encoded at 50 inches per second). 6250 BPI is out of scope.

Sample all nine at the same instant, 1.6 MS/s per channel, with converters good for 12 real bits. One gain setting, changed by software. Channels must match within 1 % in gain and 100 ns in delay, because software measures tape skew between tracks. Input noise below 10 µV RMS over 200 kHz.

At 16 bits that is 230 Mbit/s over USB 2.0, gapless for a ten-minute reel. Laptops pause, so buffer at least 50 ms and flag any lost sample.

That stream sits centimetres from millivolt preamps. Drive chassis and laptop charger are both earthed.

A 12 V wall adapter is fine. Budget is about 150 dollars in parts per board, four layers at most, preferably no BGAs. Bring out nine test points after the preamps.
