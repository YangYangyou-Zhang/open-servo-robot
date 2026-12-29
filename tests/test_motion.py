import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src/shared'))
from action_core import Player, validate, Busy
from LX225BusServo_mi import LX225BusServo, packet, signed
from sim_uart import SimUART


class TraceUART(SimUART):
    def __init__(self, echo=True):
        super().__init__([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10], echo)
        self.trace = []
        self.missing = set()

    def write(self, data):
        self.trace.append(bytes(data))
        if (data[2], data[4]) in self.missing:
            return len(data)
        return super().write(data)

    def moves(self):
        return [(d[2], signed(d[5], d[6]), signed(d[7], d[8])) for d in self.trace if d[4] == 1]


def mixed(ms=250, hold=0):
    return validate(dict(delay=ms, hold_ms=hold, servos=[
        dict(id=1, mode=0, position=600), dict(id=2, mode=1, speed=-100)]))


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.uart = TraceUART()
        self.bus = LX225BusServo(self.uart, 0)
        self.ms = 0
        self.p = Player(self.bus, clock=lambda: self.ms)

    def tick_until(self, phase):
        for _ in range(300):
            self.p.tick()
            if self.p.phase == phase and self.p.state == 'playing':
                return
        self.fail((self.p.phase, self.p.state, self.p.error))

    def finish(self):
        for _ in range(5000):
            self.p.tick()
            if self.p.state != 'playing':
                break
            if self.p.deadline is not None:
                self.ms = self.p.deadline
        self.assertEqual('done', self.p.state, self.p.error)

    def test_old_samples_full_order_and_timing(self):
        samples = sorted((ROOT / 'examples/legacy').glob('*.json'))
        expected, duration, total = [], 0, 0
        for f in samples:
            frames = json.loads(f.read_bytes())['actions']
            for index, frame in enumerate(frames, 1):
                expected.extend((s['id'], s['position'], frame['delay']) for s in frame['servos'])
                duration += frame['delay']
                total += 1
            self.p.start(lambda: map(validate, frames), len(frames))
            self.finish()
        self.assertEqual((len(samples), total, len(expected)), (6, 57, 554))
        self.assertEqual(expected, self.uart.moves())
        self.assertEqual(duration, self.ms)

    def test_driver_wire_format(self):
        self.bus.set_speed(1, -100)
        self.assertEqual(self.uart.trace[-1], bytes.fromhex('55 55 01 07 1d 01 00 9c ff 3e'))
        for speed in (-1000, -1, 0, 1, 1000):
            self.bus.set_speed(1, speed)
            self.assertEqual(self.bus.get_mode(1), (1, speed))
        for speed in (-1001, 1001, True, 1.2):
            with self.assertRaises(ValueError):
                self.bus.set_speed(1, speed)

    def test_bad_checksum_noise_partial_echo_timeout(self):
        class Broken:
            def write(self, req):
                broken = packet(0, 28, (4, 0))
                broken[-1] ^= 0x80
                self.queue = list(b'\x00\x55' + req + broken + packet(1, 28, (7, 0)) + packet(0, 28, (0, 0)))
                return len(req)

            def any(self):
                return bool(self.queue)

            def read(self, n):
                return bytes((self.queue.pop(0),)) if self.queue else None

        broken = Broken()
        broken.queue = []
        self.assertEqual(LX225BusServo(broken).read_angle(0), 0)
        for echo in (True, False):
            self.uart.echo = echo
            self.assertEqual(self.bus.get_servo_id(0), 0)
            self.assertIsNone(self.bus.get_servo_id(77))
            self.assertIsNone(self.bus.read_angle(77))
            self.assertEqual(self.bus.get_temp(1), 26)
            self.assertEqual(self.bus.get_vin(1), 7400)

    def test_capture_live_and_unavailable(self):
        self.uart.nodes[0]['position'] = 0
        self.bus.set_speed(1, 0)
        data = {'servos': [{'id': 0, 'position': 500}, {'id': 1, 'mode': 1, 'speed': 40}]}
        result = self.p.capture(data)['servos']
        self.assertEqual((0, 40), (result[0]['position'], result[1]['speed']))
        self.assertEqual(self.bus.get_mode(1), (1, 0))
        self.uart.missing.add((0, 28))
        with self.assertRaises(OSError):
            self.p.capture(data)
        self.uart.missing.clear()
        self.uart.nodes[0]['locked'] = False
        self.uart.nodes[1]['locked'] = False
        for servos in ([{'id': 0, 'mode': 0}], [{'id': 1, 'mode': 1, 'speed': 40}]):
            with self.assertRaisesRegex(ValueError, '锁定'):
                self.p.capture({'servos': servos})

    def test_validation(self):
        for bad in [dict(mode=1, position=500), dict(mode=2), dict(mode=0, position=-1),
                    dict(mode=1, speed=True), dict(mode=1, speed=1001), dict(position=None)]:
            with self.assertRaises(ValueError):
                validate(dict(delay=100, servos=[dict(id=1, **bad)]))
        with self.assertRaises(ValueError):
            mixed(0)
        with self.assertRaises(ValueError):
            validate(dict(delay=1, servos=[dict(id=1, position=0)] * 2))

    def test_pause_resume_hold_then_repeat_and_revert(self):
        seq = [mixed(250, 100), validate(dict(delay=50, servos=[dict(id=2, position=700)]))]
        self.p.start(lambda: seq, 2, 2)
        self.tick_until('run')
        self.assertEqual(self.bus.get_mode(2), (1, -100))
        self.ms = 80
        self.p.pause()
        self.assertEqual(self.bus.get_mode(2), (1, 0))
        self.ms += 4000
        self.p.resume()
        self.tick_until('run')
        self.assertEqual(self.p.deadline-self.ms, 170)
        self.ms += 170
        self.p.tick()
        self.assertEqual(self.bus.get_mode(2), (1, 0))
        self.p.pause()
        self.ms += 40
        self.p.resume()
        self.finish()
        self.assertEqual(self.ms, 4840)
        self.assertEqual(self.bus.get_mode(2), (0, 0))
        self.assertEqual(self.uart.moves()[-1], (2, 700, 50))

    def test_stop_busy_failure_cleanup(self):
        self.p.start(lambda: (mixed(30000), mixed()), 2)
        self.tick_until('run')
        with self.assertRaises(Busy):
            self.p.start(lambda: [mixed()], 1)
        self.uart.missing.add((2, 30))
        self.p.stop()
        self.assertEqual(self.p.state, 'error')
        self.assertEqual(self.uart.nodes[2]['speed'], 0)
        self.assertTrue(any(d[4] == 12 for d in self.uart.trace))
        with self.assertRaises(Busy):
            self.p.idle()
        self.uart.missing.clear()
        self.p.stop()
        self.p.tick()
        self.assertEqual(len(self.uart.moves()), 1)
        self.assertEqual(self.p.state, 'stopped')

    def test_jog_timeout_late_packet(self):
        d = dict(id=1, speed=100, seq=0, token='press')
        self.p.jog(d)
        self.ms = 800
        self.p.jog(dict(d, seq=1))
        self.ms = 1699
        self.p.tick()
        self.assertEqual(self.bus.get_mode(1), (1, 100))
        self.ms += 1
        self.p.tick()
        self.assertEqual(self.bus.get_mode(1), (1, 0))
        with self.assertRaises(Busy):
            self.p.jog(dict(d, seq=2))
        self.p.end_jog('early')
        with self.assertRaises(Busy):
            self.p.jog(dict(d, token='early'))

    def test_lost_preload_or_reply_never_launches_old_target(self):
        for cmd in (7, 8):
            with self.subTest(cmd=cmd):
                self.p.sync_group = (1, 2)
                self.bus.set_mission_angle(2, 50, 700)
                self.uart.missing.add((2, cmd))
                frame = validate(dict(delay=300, servos=[dict(id=i, position=600) for i in (1, 2)]))
                self.p.start(lambda: [frame], 1, sync=True)
                for _ in range(25):
                    self.p.tick()
                self.assertEqual(self.p.state, 'error')
                self.assertIn('ID 2', self.p.error)
                self.assertFalse(any(d[4] == 11 for d in self.uart.trace))
                self.uart.missing.clear()

    def test_preload_cancel(self):
        self.p.sync_group = (1, 2)
        seq = [validate(dict(delay=50, servos=[dict(id=i, position=10) for i in (1, 2)]))]
        self.p.start(lambda: seq, 1, sync=True)
        self.tick_until('position')
        self.p.tick()
        self.p.stop()
        self.assertFalse(any(d[4] == 11 for d in self.uart.trace))
        seq[0]['servos'][0]['position'] = 765
        self.p.start(lambda: seq, 1, sync=True)
        self.finish()
        self.assertEqual(self.uart.nodes[1]['target'][1], 765)
        self.assertEqual(sum(d[4] == 11 for d in self.uart.trace), 1)


if __name__ == '__main__':
    unittest.main()
