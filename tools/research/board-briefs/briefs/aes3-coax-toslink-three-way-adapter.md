# AES3 / coax / TOSLINK adapter, any input to all outputs

Need: rack-shelf box for a small radio station. One box has the wrong digital audio output for the next. Pick one of three inputs on a switch; all three outputs run at once. No processor; bits pass untouched, channel status included.

**Interfaces**
- XLR in/out: AES3, 110 ohm balanced. Input 2-7 Vpp nearby, down to 200 mV after a long run. Output at least 2 Vpp into 110 ohm.
- RCA in/out: S/PDIF, 75 ohm. Output 0.5 Vpp terminated, input good to 200 mV.
- TOSLINK in/out.

XLR and RCA ports must be galvanically isolated from the electronics. We've had hum from racks tied together through an RCA shell.

**Rates:** stereo, 32 to 192 kHz on copper, so up to 24.6 Mbaud. Common optical modules stop at 16 Mb/s, so 96 kHz is acceptable there; print the limit beside the jack.

**Power:** USB-C, 5 V, under 100 mA, no data. Power and signal-present LEDs.

**Watch:** the receiver downstream recovers its clock from our edges. A weak input that comes out with unequal highs and lows is jitter to it. Add under 2 ns peak-to-peak, copper to copper. A strong unselected XLR feed must not leak into a weak RCA one. With no input, outputs stay quiet instead of chattering.

Inputs on one long edge, outputs on the other, switch and LEDs on a short one. Two layers preferred.
