# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.parts: the parts library, sourced records of electronic parts and what computes with them.

    library      the record format: check, load, records, missing, interpolate
    board        board records and the part table the board physics reads
    lookuptable  which board records may name a part, from the generated lookup.json
    generic      low, typical and high values of a part of which only the class and a few facts are known
    regulator    operating point and ripple rejection of a linear regulator record
    charger      charge current, temperature and time of a linear charger record
    zener        voltage and current of a Zener diode record
    windings     circuit, coupling and saturation of a coupled inductor, transformer or common-mode choke record
    protection   clamping voltage and SPICE subcircuit of an ESD or surge protector record
    bridge       conduction loss and drop of a bridge rectifier record
    igbt         conduction and switching loss of an IGBT record and its diode in a hard-switched leg
    jfet         the self-bias point of a JFET record over its spread of IDSS and cut-off voltage, transconductance and gain
    sense_resistor  the voltage, power margin and error of a current-sense resistor record at a current and a temperature
    fuse         load, cold and hot resistance and the melting integral of a pulse for a fuse record
    resettable_fuse  hold current at a temperature, voltage drop and tripped current of a polymer PTC record
    ntc          resistance at a temperature or the reverse, tolerance and self-heating of a sensing NTC thermistor record
    inrush_limiter  peak current at switch-on, capacitance and loss of an inrush limiter record
    led          forward voltage, series resistor and SPICE subcircuit of a light-emitting diode record
    crystal      load capacitors and start-up margin of a crystal or ceramic resonator record
    photo        current, load voltage and bandwidth of a photodiode or phototransistor record
    switches     switching and conduction loss of MOSFET records in a converter
    spicediode   the SPICE diode equations

    python -m haslam.parts                check every record
    python -m haslam.parts find NAME      the records of a part
    python -m haslam.parts generic inductor inductance_uH=10 side_mm=4       what the records say of such a part
    python -m haslam.parts index          the index page; also writes lookup.json and tables/
    python -m haslam.parts compare        board records against full records of the same parts
"""
