# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The row reader of partgen_board.py on made-up pages."""
import unittest

import partgen_board as pb
from partgen_board_mcu import ENTRIES

BOOK = [pb.squeeze(t) for t in ('Contents','Table 7. Supply current\n  Run   48 MHz   3.40  −  4.10  mA\n  95   105   µA/MHz','Table 8 (continued)  5.5')]


def read(line):
    return pb.rows(line,[BOOK],'x')


class Board(unittest.TestCase):
    def test_a_row_gives_its_value_unit_and_place(self):
        out,bad = read('supply_A | 2 | /3.40/4.10 | 1e-3 | Table 7 | run, 48 MHz | Run 48 MHz 3.40 - 4.10 mA')
        assert not bad
        assert out['supply_A']==dict(typ=0.0034,max=0.0041,cond='run, 48 MHz: typ 3.40 mA, max 4.10 mA',src='ds',loc='p. 2, Table 7')

    def test_a_value_per_mhz_is_multiplied_and_says_so(self):
        out,bad = read('supply_A | 2 | /95/ | 48*1e-6 | Table 7 | run, 48 MHz | 95 105 uA/MHz')
        assert not bad and out['supply_A']['typ']==0.00456 and out['supply_A']['cond'].endswith('typ 95 uA/MHz')

    def test_what_the_sheet_does_not_print_is_refused(self):
        assert 'does not print' in read('supply_A | 3 | /3.40/ | 1e-3 | Table 7 | run | Run 48 MHz 3.40')[1][0]
        assert 'is not in' in read('supply_A | 2 | /3.4/ | 1e-3 | Table 7 | run | Run 48 MHz 3.40')[1][0]
        assert 'no "Table 9"' in read('supply_A | 2 | /3.40/ | 1e-3 | Table 9 | run | Run 48 MHz 3.40')[1][0]
        assert 'no "Table 8"' in read('supply_A | 2 | /3.40/ | 1e-3 | Table 8 | run | Run 48 MHz 3.40')[1][0]

    def test_a_proof_may_skip_text_and_a_number_stands_by_itself(self):
        assert pb.holds(BOOK[1],'Run 48 MHz ... 4.10 mA') and not pb.holds(BOOK[1],'4.10 mA ... Run')
        assert pb.prints('48 MHz 3.40','3.40') and not pb.prints('13.40','3.40') and not pb.prints('3.40.1','3.40')

    def test_two_states_that_run_together_are_added_and_marked(self):
        a = 'supply_max_A | 2 | /3.40/ | 1e-3 | Table 7 | run | Run 48 MHz 3.40\n'
        out,bad = pb.rows(a+'+supply_max_A | 2:1 | /12.5/ | 1e-3 | radio | sending | TX 12.5 mA',[BOOK,['TX 12.5 mA']],'x')
        assert not bad and out['supply_max_A']==dict(typ=0.0159,cond='computed, the sum of run: typ 3.40 mA + sending: typ 12.5 mA',src='ds',
                                                     loc='p. 2, Table 7; p. 1, radio of ds2',method='computed')
        assert 'other kinds' in read(a+'+supply_max_A | 2 | //4.10 | 1e-3 | Table 7 | run | Run 48 MHz 3.40 - 4.10')[1][0]

    def test_entry_names_are_unique(self):
        names = [e[0] for e in ENTRIES]
        assert len(names)==len(set(names))


if __name__=='__main__':
    unittest.main()
