# Guestbook HAT for an old telephone

My design and technology class restores old telephones and turns them into guestbooks for weddings. You lift the handset, hear a greeting, and leave a message after the beep. A Raspberry Pi Zero 2 W inside the phone does the playing and recording. The USB sound dongle and loose wires between them are what fail, so we'd like one board on the Pi's header instead.

It connects by screw terminals to whatever the phone already has:

- the microphone, either an original carbon capsule, which likes around 20 mA and answers with hundreds of millivolts, or an electret, which wants under 1 mA and gives a few millivolts
- the earpiece, roughly 150 ohms, loud enough in a noisy room but never painful
- the hook switch, open or closed at rest
- the dial's two contacts

No two phones match and none comes with a drawing. A fourteen-year-old should be able to pick the microphone type on the board, and a wrong choice or crossed wires must do no damage.

The handset cord is a metre and a half of unshielded wire lying beside the Pi's Wi-Fi antenna. Speech must come out free of buzzing.

Please keep to the Zero's 65 x 30 mm outline and holes, include the HAT identification memory, and take power from the Pi. The phone is never connected to a telephone line, and the bell stays silent.
