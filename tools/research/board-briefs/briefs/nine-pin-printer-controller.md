# Replacement controller for a nine-pin dot matrix printer

This replaces the dead logic board of a wide-carriage Epson-type printer, used for multipart forms.

**Host side:** USB device, Centronics parallel (36-pin socket, 5 V TTL) and RS-232 on a DE-9. One at a time.

**Mechanism side:**
- Printhead: nine solenoids, 24 V, about 19 ohm each, plus a 10 k thermistor, on 400 mm of flat cable that moves with the carriage
- Carriage stepper: four-phase, six-wire, 11 ohm, 0.7 A per phase
- Paper stepper: same type, 78 ohm, 0.3 A
- Home and paper-end sensors (5 V opto-interrupters), cover switch
- Three buttons, four LEDs

**Power:** a 24 V, 5 A supply inside the case.

**Performance:** 80 characters per second of ESC/P text, close to 1000 strikes per second on each pin. A strike lasts about 0.33 ms, and all nine may fire together. Current must be gone before the next strike, and strike energy must hold when the rail moves 10 %.

**Protection:** a coil left on burns out in seconds and heads are scarce. No firmware fault may hold a pin on beyond 0.5 ms, and a shorted driver must cause head power to be removed. An open cover or hot head stops printing.

The host cable grounds meet an 11 A pulsed load here; characters must not be corrupted while printing.

Processor, drivers, mechanism connectors and board size are open. Host connectors share one edge.
