"""Measure chunk upload and cancellation on a dedicated simulated MicroPython board."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import time

import requests


CLOCK = time.perf_counter
ROW = b'{"delay":200,"servos":[{"id":1,"position":400,"mode":0}]}'


def exercise(url):
    url = url.rstrip('/') + '/api/'
    client = requests.Session()
    worker = requests.Session()
    client.trust_env = worker.trust_env = False

    def status():
        response = client.get(url + 'status', timeout=15)
        response.raise_for_status()
        return response.json()

    def post(op, **kw):
        response = client.post(url + op, timeout=30, **kw)
        response.raise_for_status()
        return response.json()

    def upload(count):
        raw = b'{"actions":[' + b','.join([ROW] * count) + b']}'
        st = status()
        if (not st['simulated'] or st['platform'] != 'mpy' or st['preparing'] or
                st['state'] not in ('idle', 'done', 'stopped')):
            raise RuntimeError('Use an idle MicroPython simulator with no other clients')
        if len(raw) > st['max_bytes']:
            raise ValueError('File exceeds configured limit')
        start = CLOCK()
        token = post('begin', json={'name': '', 'size': len(raw), 'control_id': st['control_id']})['token']
        for offset in range(0, len(raw), 4096):
            post('chunk', params={'token': token, 'offset': offset}, data=raw[offset:offset+4096])
        print('Uploaded', len(raw), 'bytes in', round(CLOCK()-start, 2), 's', flush=True)
        return {'token': token, 'control_id': st['control_id']}

    def cancel(op, payload):
        task = pool.submit(worker.post, url + op, json=payload, timeout=120)
        deadline = CLOCK() + 15
        while not task.done() and CLOCK() < deadline:
            st = status()
            if st['preparing'] and st['checked'] > 2:
                break
            time.sleep(0.05)
        else:
            raise RuntimeError('No progress during ' + op)
        start = CLOCK()
        post('stop', json={})
        delay = (CLOCK()-start)*1000
        response = task.result(10)
        assert response.status_code == 409, response.text
        after = status()
        assert not after['preparing'] and after['state'] == 'stopped' and not after['error'], after
        print('Cancelled', op, 'at', st['checked'], 'frames, stop response', round(delay, 1), 'ms', flush=True)

    with client, worker, ThreadPoolExecutor(1) as pool:
        payload = upload(500)
        try:
            cancel('finish', payload)
            assert not status()['selected']
            payload = upload(4300)
            start = CLOCK()
            task = pool.submit(worker.post, url + 'finish', json=payload, timeout=120)
            samples = []
            while not task.done():
                samples.append(status())
                try:
                    task.result(timeout=0.55)
                except TimeoutError:
                    pass
            response = task.result()
            response.raise_for_status()
            assert response.json()['count'] == 4300
            elapsed = CLOCK()-start
            progress = [s['checked'] for s in samples if s['preparing']]
            assert progress and max(progress) > 0 and progress == sorted(progress), progress
            print('Validated 4300 frames in', round(elapsed, 2), 's, minimum sampled heap',
                  min(s['free'] for s in samples), 'bytes, last progress', max(progress), flush=True)
            cancel('play', payload)
        finally:
            if status()['simulated']:
                post('stop', json={})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    exercise(parser.parse_args().url)
