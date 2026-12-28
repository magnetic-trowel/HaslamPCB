# Show player for an animatronic head

This board runs a talking figure in a haunted house or shop window without a computer. Someone steps up, it plays a recorded voice, and eight hobby servos move jaw, eyes and neck in time.

Shows live on a microSD card: a WAV file plus a motion track, 50 positions a second for each servo. Jaw and voice must stay within 40 ms of each other to the end of a five-minute show. A push button or a PIR module (3.3 V output, needs 5 V) starts it, on up to 3 m of wire.

Shows are made on the same board. Eight knobs, one per servo, and a record button: the voice plays while the operator performs, and the board stores the moves.

A 12 V, 5 A brick feeds everything. The servos are the usual three-pin kind, run at 6 V. Allow 0.4 A each when moving, all eight at once, and 1 A if stalled; two may jam together. A jammed jaw must not reset the board or stop the voice.

The speaker is 4 ohm, 3 W. Between lines the room is quiet and the head hangs at ear height, so servo bursts and pulse edges must not be heard as buzz or ticks.

It runs six hours an evening inside a foam head with little air. Processor, amplifier and layout are yours. No Wi-Fi needed; USB for firmware.
