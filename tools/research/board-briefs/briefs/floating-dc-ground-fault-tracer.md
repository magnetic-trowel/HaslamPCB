# Tracing an earth fault on a live 125 V control battery

The battery earth is the fault every student on my station electricians' course dreads. A 125 V control battery floats on purpose, so the first earth fault does no harm, but it has to be found before a second one trips or disables something. None of the hundred feeders can be switched off.

I want one portable instrument. Three leads go to battery positive, battery negative and station earth. It puts a very slow alternating signal between the battery and earth, somewhere from 0.5 to 5 Hz. The student then moves a clamp from feeder to feeder, around both conductors together so the load current cancels, and the display shows the fault resistance on that feeder.

It should pick out a 50 kohm fault on a feeder with 1 uF of its own cable capacitance, in a 20 uF system. At 1 Hz that microfarad is about 160 kohm, so healthy long feeders carry signal too; only the part in step with the voltage counts. Real fault current there is 0.1 to 0.2 mA. A reading within 30 seconds, good to 20 %, is fine.

The clamp is a split-core fluxgate head we own, on a 3 m lead: it needs +/-5 V at 30 mA and returns 10 mV per mA. Up to 100 mA of standing imbalance may remain in the jaw.

Some digital relay inputs respond to a few milliamps, so the signal is limited to 1 mA peak and must not shift the battery more than 20 V. With any single part failed, and either battery pole solidly earthed, no more than 3 mA may flow through the instrument. That limit cannot depend on software. The battery can reach 145 V on charge, either pole may already be at earth, and opening breaker coils throws spikes of a couple of kilovolts.

Case, buttons and clamp lead need reinforced isolation from the battery leads. It runs eight hours from its own rechargeable pack, never from the mains or the battery under test, and charges by USB-C only with the test leads unplugged.

It needs a small display and three buttons, and must refuse to inject if the leads are wrong. Injection method, frequency and processor are open.
