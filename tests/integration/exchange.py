"""Send a browser export to an isolated simulator and verify both shipped examples."""
import argparse
import json
from pathlib import Path
import secrets
import time
from urllib.parse import quote

import requests


def exercise(base, exported):
    session = requests.Session()
    session.trust_env = False
    url = base.rstrip('/') + '/api/'

    def get(op):
        r = session.get(url + op, timeout=15)
        r.raise_for_status()
        return r.json()

    def post(op, **data):
        data['control_id'] = control
        r = session.post(url + op, json=data, timeout=15)
        r.raise_for_status()
        return r.json()

    def idle():
        st = get('status')
        if not st['simulated'] or st['preparing'] or st['state'] not in ('idle', 'done', 'stopped'):
            raise RuntimeError('Use a dedicated idle simulator')
        return st['control_id']

    def wait_done(count):
        until = time.perf_counter() + 20
        while time.perf_counter() < until:
            st = get('status')
            if st['state'] != 'playing':
                assert st['state'] == 'done' and st['frame'] == count, st
                return
            time.sleep(0.12)
        raise TimeoutError('Playback did not finish')

    control = idle()
    paths = [exported, *sorted((Path(__file__).resolve().parents[2] / 'examples').glob('*.json'))]
    for path in paths:
        assert idle() == control
        raw = path.read_bytes()
        frames = json.loads(raw)['actions']
        name = '验收_' + secrets.token_hex(4) + '.json'
        if name in get('files')['files']:
            raise FileExistsError(name)
        created = False
        try:
            token = post('begin', name=name, size=len(raw))['token']
            for offset in range(0, len(raw), 4096):
                r = session.post(url + 'chunk', data=raw[offset:offset+4096],
                                 params={'token': token, 'offset': offset}, timeout=15)
                r.raise_for_status()
            result = post('finish', token=token)
            created = True
            assert result['count'] == len(frames)
            assert session.get(url + 'download?name=' + quote(name), timeout=8).content == raw
            post('play', name=name)
            wait_done(len(frames))
            expected = {v['id']: v for frame in frames for v in frame['servos']}
            live = post('read', ids=list(expected))
            assert not live['failed'] and len(live['servos']) == len(expected)
            for node in live['servos']:
                target = expected[node['id']]
                assert node['mode'] == target.get('mode', 0), node
                if node['mode']:
                    assert node['speed'] == 0, node
                else:
                    assert node['position'] == target['position'], node
            print(path.name, len(raw), 'bytes identical, final pose and zero speeds OK')
        finally:
            if created and get('status')['simulated']:
                if get('status')['state'] == 'playing':
                    control = post('stop')['control_id']
                post('delete', name=name)

    start = time.perf_counter()
    try:
        post('play', action={'delay': 8, 'servos': [
            {'id': i, 'mode': 1, 'speed': 50 if i % 2 else -50} for i in range(1, 11)]}, repeat=99)
        while True:
            st = get('status')
            assert st['state'] == 'playing', st
            if st['cycle'] >= 2:
                break
            if time.perf_counter()-start > 10:
                raise TimeoutError('No progress in fast playback')
            time.sleep(0.04)
    finally:
        stop = time.perf_counter()
        control = post('stop')['control_id']
    print('Short frames, stop acknowledged in', round((time.perf_counter()-stop)*1000, 1), 'ms')
    assert get('status')['state'] == 'stopped'
    live = post('read', ids=list(range(1, 11)))
    assert not live['failed'] and all(n['speed'] == 0 for n in live['servos'])
    for sid in range(1, 11):
        post('mode', id=sid, mode=0)
    print('Ten motors stopped, position mode restored')
    session.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    parser.add_argument('exported', type=Path, help='export.json from browser.py on the other platform')
    args = parser.parse_args()
    exercise(args.url, args.exported)
