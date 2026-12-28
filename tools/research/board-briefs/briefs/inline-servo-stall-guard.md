# In-line guard for a hobby servo that stalls

My hexapod has 18 servos on one 6 V supply. When a leg jams, that servo sits stalled until it cooks or drags the supply down, and the whole robot falls over. I want a little stick between each servo and its cable that deals with the stuck one.

One end takes the cable from the controller, the other takes the servo, on normal three-pin 0.1 inch servo connectors. It can be 12 mm wide at most, and I'll cover it in clear heatshrink.

The servos are MG996Rs. They run at 0.5 to 0.9 A and stall at about 2.5 A. The catch is that every start pulls the full stall current for up to a tenth of a second, and that has to get through untouched. If it's still pulling that much after roughly a second, it's stuck: cut the power, wait about five seconds, try again, forever. Half a second or two seconds is fine too, I'm not fussy. A dead short should be cut at once, before the other 17 notice.

Connectors aside, it should lose less than 100 mV at 1 A. The control pulse can go straight through.

One LED: on when powered, clearly different when tripped.

No processor, please: I don't want to program 18 of them.
