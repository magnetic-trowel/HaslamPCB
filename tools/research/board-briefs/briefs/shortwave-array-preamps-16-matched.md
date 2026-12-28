# Sixteen matched receive preamplifiers for a shortwave direction-finding array

Hi,

Thanks for agreeing to look at this.

I have sixteen passive receive antennas in a field, used for ionospheric research between 8 and 20 MHz. Each one feeds its own filter and preamplifier, and then one input of a sixteen-channel digitiser. We get the direction of arrival from the phase differences between channels, so any phase difference the electronics add becomes a pointing error.

I built the present preamps by hand, one at a time. On the network analyser they fall within about 5 degrees of each other. Trimming them never held. I'd like to replace the lot with a single board, built by machine from the same reels, with a built-in way to measure whatever mismatch remains.

## The signal path

There are sixteen identical channels, each 50 ohm in and 50 ohm out:

- Gain of about 20 dB from 8 to 20 MHz, flat within 1 dB.
- Noise figure of 8 dB or better. The band itself is noisy.
- Filtering before the gain. Medium-wave broadcasters below 1.7 MHz should be at least 35 dB down, and FM broadcast above 88 MHz likewise.
- Strong shortwave stations inside the band are normal. I'd like an output intercept of +30 dBm or better.

## Matching, the real job

One degree at 20 MHz is only about 140 ps. I had assumed that meant equal track lengths, but the filters turn out to matter more. In a filter with 40 ns of delay, a 1 % shift in its corner frequency moves the phase by nearly 3 degrees. A sharper filter is therefore harder to match, and you may prefer a gentler one that only just meets the rejection figures. I leave that balance to you.

My targets are:

| | Channel to channel, 8 to 20 MHz |
|---|---|
| As built, no trimming | within 5 degrees, no worse than mine |
| After correction in software | within 1 degree |
| Change over an hour, with the hut warming by 10 °C | under 0.5 degree |

The last line is about differences only. All sixteen moving together is harmless; one end of the board running warmer than the other is not.

I don't want sixteen trimmers. If you believe an adjustment is unavoidable, please tell me before you draw it.

## The test signal

I have a generator that supplies 0 dBm at any frequency in the band. I want to feed it into one connector and have it appear at all sixteen channel inputs, ahead of the filters, at around -50 dBm. We would run this for a few seconds every hour and correct the data afterwards.

The distribution network has to be better than the channels it is checking: 0.3 degree between branches, or else stable enough that I can measure its errors once and store them. The injected phase must also not depend on what the antenna happens to look like that day, because these antennas are not a good 50 ohms over the whole band and rain changes them. How you deal with that is open. When the test signal is off, the network must not connect channels to each other, or add noise I'd notice.

On and off is a single 3.3 V logic line from the digitiser. Unplugged should mean normal reception.

Isolation between any two channels needs to be 50 dB or more. At 40 dB, a strong signal in one channel can already pull its neighbour by half a degree.

## Power and surroundings

The hut has a 12 V linear supply good for 2 A, shared with nothing noisy. I'd like the board to stay within 1.5 A. If you want to drop the voltage with a switching converter, remember that its harmonics land right in the receive band, and the antennas are a few metres from the hut wall. If you drop it linearly, the heat has to go somewhere that doesn't upset the matching.

The antenna cables are 30 m of coax each, buried for most of the way. We have summer thunderstorms. The main arresters are at the hut entry and are not your concern, but the inputs should survive what gets past them. Protection parts add capacitance that varies between samples and with signal level, so please count them in both the matching and the intercept figures.

## Mechanical

The board goes in a 1U rack case with the sixteen antenna connectors along the rear and the sixteen outputs along the front, all SMA and in the same order. The test input and power can go wherever suits you. The largest board I can take is 420 x 200 mm. Four layers is fine.

No processor is needed; the digitiser does all the thinking.

Tell me if any of these numbers fight each other. I would rather relax one now than discover it in the field.

Best regards
