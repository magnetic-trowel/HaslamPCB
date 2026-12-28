# Solid-state electrostatic headphone amplifier, stereo, on ±400 V rails

This is the amplifier board for a DIY electrostatic headphone amp. A separate, already-built supply gives me regulated +400 V and -400 V (60 mA each), ±15 V (200 mA) and ground. The board takes balanced line level in, drives the four stators of a "Pro bias" five-pin headset, and makes the 580 V diaphragm bias. I have built tube gear and own an HV probe, but the finished box will be used by my family, so I want it to fail quietly.

## What the headphones need

There is a left and a right diaphragm, each between two stators driven in opposite phase. The drive I am after is what the good commercial energisers give: 400 V rms between the two stators of one ear, which is ±283 V peak on each stator, with THD under 0.05 % at 100 V rms and 1 kHz. Treat each stator as 120 pF to ground, cable included. Full swing at 20 kHz then takes a little over 4 mA peak from each output, in both directions, and that has to come from the standing current if the stage is class A. Response to 50 kHz or better at small signal.

Voltage gain is about 60 dB, from balanced XLR at 2 V rms maximum, through a volume control wired from the front panel (four-gang, 50 kohm, on a header). The XLRs are on the back panel and also come in on wires. Input-referred noise matters because a gain of a thousand follows it: aim for under 1 mV rms at the stators, audio band, inputs shorted and the volume at maximum.

DC is as important as AC. After warm-up each stator should sit within 10 V of ground and the pair within 10 V of each other, and stay there from a cold start to a hot box. Trimmers are fine for the first setup, but not something to revisit monthly.

## Bias

580 V, a few volts either way, at essentially no current, fed through several megohms so that a diaphragm touching a stator gives a harmless trickle and not an arc. Where the 580 V comes from is open; I would like it generated here from the rails I have. It should rise over some seconds and be quiet, because ripple on it is audible. I need a way to measure it, bearing in mind that an ordinary 10 Mohm meter will drag down anything behind that resistor.

## Voltages and spacing

Bias against the negative rail is 980 V. Stator against stator can reach nearly 800 V on a fault. All this lives a few centimetres from a differential pair looking at millivolts. Use the uncoated-surface figures from IPC-2221 as the floor, which come to about 5 mm at 980 V and 4 mm at 800 V, and say in the notes where you relied on coating or a slot instead. Our summers are humid and dust collects. Watch resistors too: a normal 1206 is typically rated for 200 V, whatever its wattage, and feedback resistors here see hundreds of volts of audio.

## Heat

With 8 mA standing in each of the four outputs, the output stages alone burn 25 W across the 800 V, more if you choose more current. That heat goes to a finned side panel along one long edge of the board. The device tabs will mostly be live at several hundred volts and the panel is earthed. The input pairs should not feel the gradient, or the offset will wander with the volume and the weather.

High-voltage PNP and P-channel parts have mostly gone out of production. Pick a topology that lives on transistors I can buy today and that survive the full 800 V, singly or stacked. No salvaged or matched-by-seller parts.

## Safety behaviour

- No output may deliver more than about 15 mA into a fault, whatever fails in the signal path ahead of it. A shorted headphone cable must destroy nothing.
- If the offset of any output goes beyond about 50 V, or either HV rail or ±15 V is missing, bias and drive should be removed and stay off until power is cycled. The supply has an enable input for the two HV rails: pull to ground to run (it sits at 5 V through 10 kohm), open to shut down. The ±15 V comes up with the mains switch regardless, and the HV takes about two seconds to rise after enable.
- Everything on this board below 60 V within 10 seconds of switch-off, even with the supply unplugged, plus a neon or LED that shows HV is still present.

The headphone socket is on the front panel, on short silicone-insulated wires to pads or a suitably rated terminal. HV power enters at the back, away from the line inputs. Board size up to 250 x 160 mm; two layers if the spacing works out. Mains supply, chassis and volume pot are not part of this job.
