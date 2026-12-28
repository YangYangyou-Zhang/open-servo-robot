"""Run v0.1 examples on an idle simulated HTTP endpoint using their original timings."""
import json
from pathlib import Path
import sys
import time
import requests


def exercise(base):
    s = requests.Session()
    s.trust_env = False
    base = base.rstrip('/')

    def api(op, obj=None, data=None):
        r = s.request('GET' if obj is None and data is None else 'POST', base+'/api/'+op,
                      json=obj, data=data, timeout=60)
        r.raise_for_status()
        return r.json()

    def check():
        st = api('status')
        if not st['simulated'] or st['state'] in ('playing', 'paused', 'jog') or st.get('preparing'):
            raise RuntimeError('Requires an idle simulator')
        return st['control_id']

    check()
    folder = Path(__file__).resolve().parents[2] / 'examples/legacy'
    paths = sorted(folder.glob('*.json'))
    total = commands = 0
    for path in paths:
        control = check()
        raw = path.read_bytes()
        seq = json.loads(raw)['actions']
        token = api('begin', {'name':'','size':len(raw)})['token']
        for i in range(0,len(raw),4096):
            api('chunk?offset=%d&token=%s' % (i,token), data=raw[i:i+4096])
        assert api('finish',{'token':token})['count'] == len(seq)
        target = {servo['id']:servo['position'] for frame in seq for servo in frame['servos']}
        start = time.perf_counter()
        result = api('play', {'token': token, 'control_id': control})
        prepared = time.perf_counter()
        while result['state'] == 'playing' and time.perf_counter() - start < 60:
            time.sleep(0.25)
            result = api('status')
        elapsed = time.perf_counter() - start
        assert result['state']=='done' and result['frame']==len(seq), result
        assert elapsed >= sum(f['delay'] for f in seq)/1000
        actual = api('read', {'ids':list(target)})
        assert not actual['failed'] and {n['id']:n['position'] for n in actual['servos']}==target,actual
        total += len(seq)
        commands += sum(len(f['servos']) for f in seq)
        print(path.name, len(seq), 'frames, preflight', round(prepared - start, 2),
              's, total', round(elapsed, 2), 's, final pose OK', flush=True)
    assert (len(paths), total, commands) == (6,57,554)
    print('All samples passed:',total,'frames,',commands,'position targets')


if __name__ == '__main__':
    exercise(sys.argv[1])
