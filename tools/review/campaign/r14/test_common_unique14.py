# SPDX-License-Identifier: GPL-3.0-or-later
from unittest import TestCase
from common_audit14 import answer
from common_unique14 import groups


def comparison(a,b,p,q):
    return dict(case="one",kind="edit",board="B",seed="A",left=a,right=b,
                first_file=a,second_file=b,same_grid="True",
                peec=p,fv=q,status=answer(p,q))


class EquivalentPairs(TestCase):
    def setUp(self):
        self.copies=[dict(case="one",first="a",other="z",unmatched_values="0")]
        self.one=comparison("a","b","higher","lower")
        self.two=comparison("b","z","lower","higher")

    def test_reverse_order_and_repeat(self):
        same=comparison("a","z","overlap","overlap")
        item,=groups([self.one,self.two,same],self.copies)
        self.assertEqual(item["status"],"opposite")
        self.assertEqual(item["copies"],2)
        self.assertEqual(item["peec"],"higher")

    def test_missing_data_stays_missing(self):
        r=comparison("a","b","missing","lower")
        item,=groups([r],[])
        self.assertEqual(item["status"],"missing")
        with self.assertRaises(ValueError):
            groups([r,self.two],self.copies)
        with self.assertRaises(ValueError):
            groups([self.one],self.copies)

    def test_an_alias_cannot_win(self):
        copy=comparison("a","z","lower","lower")
        with self.assertRaises(ValueError):
            groups([self.one,self.two,copy],self.copies)
        with self.assertRaises(ValueError):
            groups([self.one,dict(self.two,same_grid="False")],self.copies)
        with self.assertRaises(ValueError):
            groups([self.one,dict(self.two,second_file="drawing",first_file="bad")],self.copies)
