"""Exercise a running, explicitly simulated instance. Run alone on the test bus."""
import argparse
import concurrent.futures
import json
from pathlib import Path
import secrets
import time
from urllib.parse import quote
import requests


def exercise(url):
    base = url.rstrip('/')
    tag = secrets.token_hex(4)
    name = '联调 ' + tag + '+（测试）.json'
    copy = '已改名 ' + tag + '.json'
    created = set()
    http = requests.Session()
    http.trust_env = False

    def request(method, path, success=True, **options):
        r = http.request(method, base + path, timeout=30, **options)
        assert r.ok == success, (path, r.status_code, r.text[:350])
        return r

    def get(op):
        return request('GET', '/api/'+op).json()

    def post(op, success=True, **data):
        if op != 'stop':
            data.setdefault('control_id', status['control_id'])
        result = request('POST', '/api/'+op, success, json=data).json()
        if op == 'stop' and success:
            status['control_id'] = result['control_id']
        return result

    def upload(raw, filename, valid=True):
        token = post('begin', name=filename, size=len(raw))['token']
        for offset in range(0, len(raw), 4096):
            request('POST', '/api/chunk?token=%s&offset=%d' % (token, offset),
                    data=raw[offset:offset+4096], headers={'Content-Type': 'application/octet-stream'})
        result = post('finish', valid, token=token)
        if filename and valid:
            created.add(filename)
        return result

    def wait(state):
        start = time.monotonic()
        while time.monotonic() - start < 6:
            data = get('status')
            if data['state'] == state:
                return data
            assert data['state'] != 'error', data
            time.sleep(0.03)
        raise AssertionError(data)

    status = get('status')
    if not status['simulated'] or status['state'] in ('playing', 'paused', 'jog') or status['preparing']:
        raise SystemExit('Refusing to exercise a real or busy bus')
    assert name not in get('files')['files'] and copy not in get('files')['files']
    print(base, status['platform'], 'initial heap', status['free'], flush=True)
    try:
        result = post('scan', start=0, end=11)
        assert [s['id'] for s in result['servos']] == list(range(1, 11)), result
        for flag in (False, True):
            result = post('lock', ids=[1, 2, 99], lock=flag)
            assert result['count'] == 2 and result['failed'] == [99], result
        post('position', id=1, position=0, delay=15)
        post('mode', id=2, mode=1)
        time.sleep(0.06)
        frame = post('capture', delay=150, hold_ms=20, servos=[{'id':1, 'mode':0}, {'id':2,'mode':1,'speed':-120}])['action']
        assert frame['servos'][0]['position'] == 0 and frame['servos'][1]['speed'] == -120, frame
        post('capture', False, servos=[{'id':99}])
        post('play', False, action={'delay':100,'servos':[{'id':2,'mode':1,'position':999}]})
        post('play', action=frame, repeat=2)
        assert wait('done')['cycle'] == 2
        assert post('read', ids=[2])['servos'][0]['speed'] == 0
        post('jog', token=tag, seq=1, id=2, speed=75)
        post('scan', False, start=0, end=1)
        wait('stopped')
        assert post('read', ids=[2])['servos'][0]['speed'] == 0
        post('jog', False, token=tag, seq=2, id=2, speed=75)
        print('capture, zero, mixed playback, repeat and jog timeout OK', flush=True)
        seq = [dict(frame, delay=5000)] + [frame]*200
        raw = json.dumps({'metadata':{'total_actions':len(seq)}, 'actions':seq}, ensure_ascii=False).encode()
        assert len(raw) > 16384
        t = time.monotonic()
        assert upload(raw, name)['count'] == len(seq)
        print('validated', len(raw), 'bytes in', round(time.monotonic()-t, 3), 's', flush=True)
        assert get('download?name='+quote(name))['actions'] == seq
        post('rename', name=name, new_name=copy)
        created.remove(name)
        created.add(copy)
        assert copy in get('files')['files']
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            run = pool.submit(request, 'GET', '/load_and_run_actions/'+quote(copy), False)
            wait('playing')
            time.sleep(0.2)
            post('play', False, action=frame)
            post('pause')
            wait('paused')
            post('resume')
            time.sleep(0.1)
            old = status['control_id']
            started = time.perf_counter()
            post('stop')
            print('stop acknowledgement ms', round((time.perf_counter()-started)*1000, 1), flush=True)
            post('play', False, action=frame, control_id=old)
            assert run.result(10).status_code == 409
        assert post('read',ids=[2])['servos'][0]['speed'] == 0
        request('GET','/load_and_run_actions/'+quote(name), False)
        request('GET','/execute_all_actions', False)
        upload(raw[:-3]+b'!!!', copy, False)
        assert get('download?name='+quote(copy))['actions'] == seq
        post('play', False)
        post('delete', name=copy)
        created.remove(copy)
        sample = Path(__file__).resolve().parents[2] / 'examples/legacy/json_test.json'
        request('POST','/upload_json',files={'file': (name, sample.read_bytes(), 'application/json')})
        created.add(name)
        start = time.monotonic()
        result = request('GET','/load_and_run_actions/'+quote(name))
        assert time.monotonic() - start >= 2.45, result.text
        assert post('read', ids=[2])['servos'][0]['mode'] == 0
        post('delete', name=name)
        created.remove(name)
        print('legacy playback, bad file recovery, abort and cleanup OK, final heap', get('status')['free'])
    finally:
        post('stop')
        for item in created:
            if item in get('files')['files']:
                post('delete', name=item)
        http.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('url')
    exercise(parser.parse_args().url)
