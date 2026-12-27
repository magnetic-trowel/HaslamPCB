# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from math import pi
from bench8 import ROLES,compare,digest,evaluate,lock,templates


class Evidence(TestCase):
    def test_interval(self):
        self.assertEqual(compare(100,100,1),'within')
        self.assertEqual(compare(105,100,1),'inconclusive')
        self.assertEqual(compare(107,100,1),'outside')
        for u in (0,-1,100,float('nan')):
            with self.assertRaises(ValueError):
                compare(100,100,u)

    def test_packet(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            records = {}
            for key,role in ROLES.items():
                path = root/(key+'.kicad_pcb')
                path.write_text(key)
                records[key] = dict(role=role,board=path.name,sha256=digest(path),
                                    violations=0,unconnected=0)
            (root/'boards.json').write_text(json.dumps(records))
            (root/'protocol.md').write_text('synthetic')
            (root/'model.json').write_text('{}')
            (root/'raw').mkdir()
            templates(root)
            with self.assertRaises(ValueError):
                lock(root,'blind')
            for kind in ('predictions','measurements'):
                path = root/f'blind-{kind}.csv'
                with path.open(newline='') as f:
                    rows = list(csv.reader(f))
                for row in rows[1:]:
                    hz = int(row[5])
                    if kind=='predictions':
                        row[6:] = [1e-9 if hz else .01,digest(root/'model.json')]
                    else:
                        raw = root/'raw'/(row[3]+'.zip')
                        raw.write_text(row[3])
                        row[6:] = ['fixture','method',100,22,'lot',18,382,18,20,digest(raw),'budget']
                        row.extend(['','','',2*pi*hz*1e-9,1e-11] if hz else [.1,.001,-.001,'',.0001])
                with path.open('w',newline='') as f:
                    csv.writer(f).writerows(rows)
            token = lock(root,'blind')
            report = evaluate(root,'blind',token)
            self.assertFalse(report['hardware_qualified'])
            self.assertEqual(len(report['rows']),36)
            self.assertEqual({r['result'] for r in report['rows']},{'within'})
            for bad in (rows[:-1],rows+[rows[1]]):
                with path.open('w',newline='') as f:
                    csv.writer(f).writerows(bad)
                with self.assertRaises(ValueError):
                    evaluate(root,'blind',token)
            with path.open('w',newline='') as f:
                csv.writer(f).writerows(rows)
            raw.write_text('changed')
            with self.assertRaises(ValueError):
                evaluate(root,'blind',token)
            predictions = root/'blind-predictions.csv'
            predictions.write_text(predictions.read_text().replace('0.01','0.02'))
            self.assertNotEqual(lock(root,'blind'),token)
            (root/'slot.kicad_pcb').write_text('changed')
            with self.assertRaises(ValueError):
                lock(root,'blind')
