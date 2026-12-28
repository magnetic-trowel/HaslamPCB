# Two-channel classroom oscilloscope, 100 MS/s, two layers

An oscilloscope that isn't a toy is this autumn's build for my electronics club: 14 to 18 year olds, each making one to keep. The microcontroller scopes we have tried use the chip's own converter and give up at half a megasample. The next step up seems to need an FPGA, which I can neither afford nor teach.

So: two channels, 8 bits, 100 MS/s on each at the same time, with the converters feeding the programmable I/O of an RP2350B directly. A design I looked at shared one converter between channels through an analogue switch, and the switch was too slow to use both at full speed. Please don't repeat that. Both together are 200 MB/s, so with around 400 kB of the chip's memory as buffer we get 2 ms of signal per capture, which is plenty.

**Inputs.** Two BNCs, 1 megohm with the capacitance ordinary 10x probes expect, so the students can compensate a probe properly. Ranges from 10 mV to 5 V per division over eight divisions, AC or DC coupling, adjustable vertical position. Analogue bandwidth of 30 MHz, falling away sensibly before 50 MHz, because aliases are a hard thing to explain to a fifteen-year-old who believes the screen. Somebody will connect 50 V DC to it on the most sensitive range and leave it there; nothing may break. It will never be used on mains.

**The rest of the outside.** A small SPI colour display, 320 x 240, as a bought-in module on a header, with three push buttons beside it. A square-wave probe adjustment terminal. USB-C for 5 V power and for sending captures to a laptop; the chip's own USB port is fast enough. The whole thing must stay under 500 mA with the backlight on. USB ground and the BNC shells will be common, and I'll teach them what that means.

**What I'd call good.** At least 6.5 effective bits with a 10 MHz sine at a middle range, and with the input terminated and the scope on 10 mV per division, a trace no thicker than two or three counts while the display is refreshing. One home builder who clocked his converter from the same family of chip saw a periodic pattern in his data, so the sampling clock deserves real thought. It has to be steady, and close to an even duty cycle, and the chip must catch each byte in the few nanoseconds when it is valid. Where that clock comes from is up to you.

It has to be a two-layer board; we order fifty at a time and the budget is what it is. That makes the main difficulty plain: sixteen data lines that can all change every 10 ns, a few centimetres from a 1 megohm input, with no spare layer to separate them.

The factory can fit the fine-pitch parts. I want the students to solder the BNCs, buttons, headers and as much of the front end as is reasonable, so use nothing smaller than 0603 there, and leave labelled places to put a probe at each stage of the signal path. The board sits open on nylon standoffs, display facing up, BNCs along the front edge and USB at the back. About 130 x 90 mm would fit our storage boxes.

Converter, gain switching, trigger scheme and supplies are yours.
