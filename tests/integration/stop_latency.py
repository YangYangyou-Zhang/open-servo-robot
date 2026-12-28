"""Measure controller dispatch to simulated zero write with trace_stop_mpy.py."""
import statistics
import sys
import time
import requests


def measure(base):
    http = requests.Session()
    http.trust_env = False
    url = base.rstrip('/') + '/api/'

    def status():
        st = http.get(url + 'status', timeout=5).json()
        if st['platform'] != 'mpy' or not st['simulated'] or st['preparing']:
            raise RuntimeError('Requires an isolated simulated board')
        return st

    def post(op, **data):
        response = http.post(url + op, json=data, timeout=8)
        response.raise_for_status()
        return response.json()

    if status()['state'] not in ('idle', 'stopped', 'done') or 'first_zero_us' not in post('stop'):
        raise RuntimeError('Run trace_stop_mpy.py first on an idle board')
    times, roundtrips = [], []
    for i in range(5):
        st = status()
        assert st['state'] == 'stopped'
        try:
            post('play', control_id=st['control_id'], repeat=2, action={'delay': 5000, 'servos': [
                {'id': 1, 'position': 650}, {'id': 2, 'mode': 1, 'speed': -100}]})
            assert status()['state'] == 'playing'
            time.sleep(0.2)
        finally:
            start = time.perf_counter()
            response = post('stop')
            roundtrips.append(round((time.perf_counter()-start)*1000, 1))
        times.append(response['first_zero_us'])
        print(i+1, times[-1], 'us to first motor zero, HTTP round trip', roundtrips[-1], 'ms')
        assert times[-1] is not None
        assert post('read', ids=[2])['servos'][0]['speed'] == 0
        assert status()['state'] == 'stopped'
    print('Medians', statistics.median(times), 'us,', statistics.median(roundtrips), 'ms')
    http.close()


if __name__ == '__main__':
    measure(sys.argv[1])
