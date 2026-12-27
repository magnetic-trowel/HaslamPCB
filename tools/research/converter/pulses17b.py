# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Vendor idle rerun with current-pulse counts insensitive to switch-node ringing."""
from buck17 import bench,parameters,reviewed,read,save,sha256,require,replace,vendor,Path,sys,ThreadPoolExecutor
from profile17b import packets


def run(root,model):
    out = root/'buck'
    board = read(out/'rated/run/compact.json')
    db,_ = reviewed()
    c = db['controllers']['compact']
    blob = model.read_bytes()
    require(sha256(blob).hexdigest()==c['spice']['sha256'],'vendor hash mismatch')
    def trial(case):
        x,p = case
        x = replace(x,current_A=.1/x.output_V)
        text = vendor(x,p,c,board['parts']).replace('.options','Cnode sw 0 20p\n.options')
        obs = bench(text,blob,x.vin_V)
        obs['frequency_Hz'] = obs['current_pulses']/140e-6
        est = packets(x.vin_V,x.output_V,p['L'],p['hz'],x.current_A)
        return dict(vin=x.vin_V,predicted=est,vendor=obs)
    with ThreadPoolExecutor(2) as pool:
        save(out/'pulses.json',list(pool.map(trial,parameters(board,db,c))))


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]))
