# Four-string PV arc detector and waveform recorder

## Job

Add-on for older string inverters that have no arc detection. It listens to four PV strings, decides whether one of them has a series arc, and opens that string's contactor. It also records raw waveforms, because our classifier is only as good as the examples we train it on. First units go on our repair-shop test wall, then beside customers' inverters. We are not asking for a certified product. We are asking for hardware that would not be the reason a system fails UL 1699B later.

## Strings

- Up to 1000 V DC open circuit, up to 20 A each, 4 or 6 mm² PV cable.
- The positive cable of each string passes through the sensor uncut. No string conductor lands on the board.
- Everything on the board is on the safe side, at 24 V and logic level, and people will have a laptop plugged into it. Insulation between string cable and electronics must be reinforced for 1000 V. Cable insulation alone does not count.
- Sensors on the board or on short leads: your decision. Either way the cables need a sensible path through the enclosure.

## Signal

An arc shows up as broadband noise. It can be as small as 2 mA in our band of interest, 30 to 100 kHz, riding on 20 A of DC. Strong arcs reach 200 mA. On the same wire:

- Inverter ripple, up to 1 A peak to peak at 16 to 20 kHz, with harmonics that fall inside the band. The strongest line differs from job to job, so any notch has to be settable, or unnecessary.
- Rapid-shutdown power-line signalling just above the band, at 130 to 145 kHz.
- Load steps when the inverter moves its operating point, up to 5 A in a millisecond.

Needed, per channel, with 20 A DC flowing:

| | |
|---|---|
| In-band noise floor | 0.3 mA rms or better |
| Largest signal without clipping before the filter | 1 A peak |
| Sampling | all four at the same instant, 250 kS/s or faster |
| Channel-to-channel leakage in band | below 1/1000 |
| Gain change from 0 to 20 A DC | under 2 dB, and known |

The leakage figure matters more than it looks. If a strong arc on string 1 leaks into channel 2, we open the wrong contactor and leave the arc burning. Strings that share an inverter input will couple through the inverter anyway; we handle that in software by comparing amplitudes, which only works if the board is not adding its own share.

The sensor is the first place this goes wrong. A small current transformer that looks perfect on the bench loses inductance with 20 A of DC through it, and the low end of the band sags.

## Decision

Processor choice is open. It must run, for four channels at once and without gaps, a 1024-point FFT per 4 ms frame plus a small neural network (about 100 kB of weights), while recording. Contactor drive must drop within 300 ms of an arc starting. At 20 A an arc can release several hundred watts, and the standard's energy allowance is gone in a second or two.

## Contactors

Four external 1000 V DC contactors, normally open, 24 V coils, 10 W each, on up to 5 m of wire. Coil held means string connected. So:

- Loss of power, a crashed processor or a pulled cable opens the string. The crash case must not depend on the crashed software.
- A trip stays latched through a power cycle, until someone presses the reset button on the front.
- Coil turn-off should not slow the contactor, and must not look like an arc to the other three channels.
- One dry changeover contact for a common alarm.

On start-up, and once a day, the board injects a known in-band signal into every sensor and checks what comes back before trusting that channel.

## Recording

Each event is saved with 2 s before and 3 s after the trigger, all four channels, unfiltered by the classifier. In the shop we also need one hour of continuous recording. At 16 bits that is 2 MB/s, so plan the memory and the interface for it: removable card, USB, or both. One isolated 5 V logic input marks when our arc generator is really arcing, and must be stored sample-aligned with the waveforms.

RS-485 to the site logger, up to 100 m, reports status and trips.

## Supply and housing

24 V DC DIN supply, 20 to 28 V, 4 A, shared with the coils. It is noisy in our band. Budget 5 W for the board itself. Cabinet is outdoors in shade, -25 to +60 °C internal. Cable sensors belong along one long side, low-voltage terminals along the other, and card, USB, button and one lamp per string at the front.

## Not included

Ground-fault detection, measurement of string voltage or DC current, parallel arcs, and the firmware.
