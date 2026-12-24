# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.parts: the parts library, sourced records of electronic parts and what computes with them.

    library      the record format: check, load, records, missing, interpolate
    board        board records and the part table the board physics reads
    regulator    operating point and ripple rejection of a linear regulator record
    charger      charge current, temperature and time of a linear charger record
    zener        voltage and current of a Zener diode record
    protection   clamping voltage and SPICE subcircuit of an ESD or surge protector record
    switches     switching and conduction loss of MOSFET records in a converter
    spicediode   the SPICE diode equations

    python -m haslam.parts                check every record
    python -m haslam.parts find NAME      the records of a part
    python -m haslam.parts index          the index page
    python -m haslam.parts compare        board records against full records of the same parts
"""
