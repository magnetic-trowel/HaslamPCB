# Two-channel ratio meter for an antenna measuring contest

The antenna contest at an amateur microwave meeting works like this: a source 50 m or so away lights up a field, one fixed reference antenna watches it, and people take turns bolting their dish to a second mount. The answer we want is the ratio between the two in dB, because the source drifts and the ratio doesn't care. The old tube ratiometer is worn out, so I'd like a battery box to replace it.

## How the signal arrives

Each antenna feeds a crystal detector, and the source is switched on and off at about 1 kHz. What reaches the box is therefore a small 1 kHz square wave on BNC, through 10 m of ordinary coax per channel. Detectors have a source resistance anywhere from 1 to 10 kohm, and some give positive output, some negative.

They are square-law: 10 dB less RF gives ten times less voltage. The strongest signal I plan for is 5 mV peak to peak, and 40 dB below that is 0.5 µV. The reference stays within the top 10 dB of the range.

The source keyer free-runs and wanders by about 1 %, and there is no sync wire to it. I can retune it by up to 10 % if 1000 Hz is a poor choice beside the 60 Hz harmonics (I also visit 50 Hz countries); tell me what number you'd like.

## What I'd like to see

- Ratio on a display readable in full sun, 0.1 dB steps, updated at least twice a second while someone is aiming a dish.
- Agreement within 0.1 dB over the top 30 dB, and within 0.3 dB at the bottom of the 40 dB range if I hold still for a few seconds.
- A "set zero" button for when the standard-gain horn is on the mount, and a peak hold.
- A warning when either channel is too strong for square law, too weak, or has lost the modulation.
- A tone from a small speaker that rises with the ratio.

## Power and box

One lithium-ion cell, charged from USB-C, and at least 10 hours of use on a charge. It goes in a diecast aluminium box small enough to hold in one hand: both BNCs on the top end, USB on the bottom, display and buttons on the face. It sits outdoors from 0 to 45 °C, often in the sun.

## Where I expect trouble

The reference can be sitting at 5 mV while the other channel is trying to read half a microvolt at exactly the same frequency. No filter will separate those, so any leakage from one to the other becomes a wrong answer that looks perfectly steady. By my sums that leakage has to be at least 110 dB down.

The speaker and the display are the other worry. I'd hate the tone to start steering its own reading. The two long coax shields also meet at the antenna mast as well as at the box. Detector DC drifts by many times the signal when the sun comes out, and it should simply not matter.

## Up to you

All-analog or digitise early and do it in a processor: I'm happy either way. The detectors, source and antennas are mine, and nothing at microwave frequency comes near this board.
