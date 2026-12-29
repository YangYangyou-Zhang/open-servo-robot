import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/shared'))
from controller import Controller, Preparing, WaitReply
from LX225BusServo_mi import LX225BusServo
from sim_uart import SimUART
from action_core import Busy

FRAME = {'delay': 100, 'servos': [{'id': 0, 'position': 123}]}


class RecordingWire(SimUART):
    def __init__(self, ids):
        super().__init__(ids)
        self.writes = []

    def write(self, data):
        self.writes.append(bytes(data))
        return super().write(data)


class Controllers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wire = RecordingWire([0, 1, 2])
        # Use the production timeout. A 1 ms deadline can expire between two
        # consecutive integer ticks before the first simulated read.
        self.c = Controller('py', tmp.name, LX225BusServo(self.wire, 0), simulated=True)

    def req(self, op, body=None, method='POST', code=200):
        raw = json.dumps(body).encode() if body is not None else b''
        out, status = self.c.dispatch(op, method, {}, raw, 'application/json')
        self.assertEqual(code, status, out)
        return out

    def put(self, name, frames):
        data = json.dumps({'actions': frames}).encode()
        token = self.req('api/begin', {'name':name, 'size':len(data)})['token']
        self.c.store.chunk(token, 0, data)
        checking = self.req('api/finish', {'token':token})
        for _ in frames:
            self.assertIsNone(checking.step())
        return checking.step()['token']

    def test_stop_during_validation_no_motion(self):
        self.put('测试.json', [FRAME]*10)
        pending = self.req('load_and_run_actions/测试.json', method='GET')
        self.assertIsInstance(pending, Preparing)
        self.assertIsNone(pending.step())
        self.req('api/scan', {}, code=409)
        self.req('api/stop', {})
        with self.assertRaises(Busy):
            pending.step()
        self.assertFalse(self.c.status()['preparing'])
        self.assertIsNone(self.c.player.job)
        self.assertIsNone(self.c.store.active)
        self.assertEqual(self.wire.nodes[0]['position'], 500)

    def test_stop_while_finishing_preserves_existing_file(self):
        self.put('测试.json', [FRAME])
        raw = json.dumps({'actions': [FRAME, FRAME]}).encode()
        token = self.req('api/begin', {'name':'测试.json','size':len(raw)})['token']
        self.c.store.chunk(token, 0, raw)
        pending = self.req('api/finish', {'token':token})
        pending.step()
        self.assertEqual(self.c.status()['checked'], 1)
        self.req('api/stop')
        with self.assertRaises(Busy):
            pending.step()
        self.assertIsNone(self.c.store.active)
        self.assertEqual(self.c.store.select('测试.json'), 1)

    def test_stale_token_not_playable(self):
        first = self.put('', [FRAME])
        second = self.put('', [FRAME, FRAME])
        self.req('api/play', dict(token=first), code=409)
        pending = self.req('api/play', dict(token=second))
        pending.step()
        pending.step()
        self.assertEqual(pending.step()['total'], 2)
        self.req('api/begin', dict(name='x.json',size=10), code=409)
        self.req('api/stop')

    def test_late_motion_after_global_stop(self):
        old = self.c.status()['control_id']
        current = self.req('api/stop', {'control_id':'unrelated'})['control_id']
        self.assertNotEqual(old, current)
        for path, payload in [('play', {'action':FRAME}), ('position', {'id':0,'position':12}),
                              ('jog', {'id':1,'speed':100,'seq':1,'token':'old'})]:
            self.req('api/' + path, dict(payload, control_id=old), code=409)
        self.assertEqual(self.c.status()['state'], 'stopped')
        self.assertIsNone(self.wire.nodes[0]['target'])
        self.assertEqual(self.wire.nodes[1]['mode'], 0)
        self.req('api/position', {'control_id': current, 'id':0, 'position':12})
        self.assertEqual(self.wire.nodes[0]['target'][1], 12)

    def test_legacy_read_and_edit_do_not_reuse_upload_token(self):
        token = self.put('测试.json', [FRAME, FRAME])
        self.req('get_actions', method='GET')
        self.assertIsNone(self.c.draft)
        self.req('delete_action', {'index': 1})
        self.req('api/play', {'token': token}, code=409)
        self.assertEqual(len(self.c.draft), 1)
        self.assertEqual(self.c.store.select('测试.json'), 2)

    def test_partial_scan_cannot_allow_broadcast_recovery(self):
        self.req('api/scan', {'start': 0, 'end': 0})
        self.req('api/rename_id', {'id':254, 'new_id':10, 'confirm':True}, code=400)
        self.assertEqual(sorted(self.wire.nodes), [0, 1, 2])

    def test_malformed_legacy_file(self):
        self.put('动作.json', [FRAME])
        self.req('upload_json', {}, code=400)
        self.req('execute_all_actions', method='GET', code=400)
        self.req('api/position', {'id':1,'position':-1}, code=400)
        self.req('api/position', {'id':1,'position':1}, method='GET', code=405)
        self.req('api/position', {'id':254,'position':1}, code=400)

    def test_small_snapshot_and_large_stream_playback(self):
        for count in (2, 180):
            with self.subTest(count=count):
                self.put('样例.json', [FRAME] * count)
                checking = self.req('api/play', {'name': '样例.json', 'repeat': 2})
                while checking.step() is None:
                    pass
                self.assertEqual(checking.cache is not None, count == 2)
                elapsed = 0
                player = self.c.player
                player.now = lambda: elapsed
                for _ in range(count * 32):
                    player.tick()
                    if player.deadline is not None:
                        elapsed = player.deadline
                    if player.state != 'playing':
                        break
                self.assertEqual((player.state, player.frame, player.cycle), ('done', count, 2), player.error)
                self.assertEqual(elapsed, 200 * count)

    def test_late_invalid_frame_and_partial_sync_never_start(self):
        name = '样例.json'
        path = Path(self.c.store.dir) / name
        for last, sync in [({'delay': 1, 'servos': [{'id':0, 'mode':1}]}, False),
                           ({'delay': 1, 'servos': [{'id':1, 'position':0}]}, True)]:
            self.c.player.sync_group = (0,)
            path.write_text(json.dumps({'actions': [FRAME, last]}), encoding='utf-8')
            pending = self.req('api/play', {'name':name, 'sync':sync})
            pending.step()
            with self.assertRaises(ValueError):
                pending.step()
            self.assertIsNone(self.c.player.job)
            self.assertIsNone(self.wire.nodes[0]['target'])
            self.assertFalse(self.c.status()['selected'])

    def test_rescan_and_mode_drift(self):
        self.assertEqual(self.req('scan_servos', {'start':0,'end':2}, 'GET')['servos'], [0,1,2])
        del self.wire.nodes[2]
        self.assertEqual(self.req('scan_servos', {'start':0,'end':2}, 'GET')['servos'], [0,1])
        self.req('api/mode', {'id':0, 'mode':1})
        self.req('api/capture', {'servos':[{'id':0,'mode':0}]}, code=400)
        self.req('api/lock', {'ids':[0],'lock':False})
        self.req('api/jog', {'id':0,'token':'x','seq':1,'speed':10}, code=400)
        self.assertEqual(self.wire.nodes[0]['speed'],0)

    def test_id_changes_and_collision(self):
        self.req('api/rename_id', {'id':1,'new_id':2}, code=400)
        self.req('api/rename_id', {'id':1,'new_id':10})
        self.assertNotIn(1, self.wire.nodes)
        self.req('api/rename_id', {'id':254,'new_id':1}, code=400)
        self.req('api/scan', {'start':0,'end':10})
        self.req('api/rename_id', {'id':254,'new_id':1,'confirm':True}, code=400)
        del self.wire.nodes[0], self.wire.nodes[2]
        self.req('api/scan', {'start':0,'end':10})
        self.req('api/rename_id', {'id':254,'new_id':1,'confirm':True})
        self.assertEqual(list(self.wire.nodes), [1])

    def test_capture_requires_torque_and_lock_uses_measured_target(self):
        self.req('api/scan', {'start': 0, 'end': 2})
        self.req('api/lock', {'ids': [0, 1], 'lock': False})
        self.req('api/capture', {'servos': [{'id': 0, 'mode': 0}]}, code=400)
        self.req('api/capture', {'servos': [{'id': 1, 'mode': 0}, {'id': 2, 'mode': 0}]}, code=400)
        self.wire.nodes[0]['position'] = 712
        self.wire.writes.clear()
        result = self.req('api/lock', {'ids': [0], 'lock': True})
        self.assertEqual(result['positions'], {0: 712})
        self.assertTrue(result['success'])
        commands = [frame for frame in self.wire.writes if frame[2] == 0 and frame[4] == 1]
        self.assertEqual(len(commands), 2)
        for frame in commands:
            self.assertEqual((frame[5] + (frame[6] << 8), frame[7] + (frame[8] << 8)), (712, 0))
        self.assertEqual(self.wire.nodes[0]['position'], 712)
        captured = self.req('api/capture', {'servos': [{'id': 0, 'mode': 0}, {'id': 2, 'mode': 0}]})
        self.assertEqual((captured['action']['servos'][0]['position'], captured['action']['servos'][1]['position']), (712, 500))
        self.req('api/lock', {'ids': [0], 'lock': False})
        self.req('api/capture', {'servos': [{'id': 0, 'mode': 0}]}, code=400)

    def test_batch_position_preflight_and_delivery(self):
        self.req('api/scan', {'start': 0, 'end': 2})
        self.req('api/positions', {'servos': [{'id': 0, 'position': 700}, {'id': 1, 'position': 300}], 'delay': 100})
        self.assertEqual((self.wire.nodes[0]['target'][1], self.wire.nodes[1]['target'][1]), (700, 300))
        self.assertEqual(self.wire.nodes[0]['target'][3], 100)

        self.req('api/mode', {'id': 1, 'mode': 1})
        for row in self.wire.nodes.values():
            row['target'] = None
        self.req('api/positions', {'servos': [{'id': 0, 'position': 700}, {'id': 1, 'position': 300}], 'delay': 100}, code=400)
        self.assertIsNone(self.wire.nodes[0]['target'])
        self.req('api/lock', {'ids': [2], 'lock': False})
        for bad in ({'servos': []}, {'servos': [{'id': 0, 'position': 700}, {'id': 0, 'position': 300}]},
                    {'servos': [{'id': 0, 'position': 1001}]}, {'servos': [{'id': 0, 'position': 700}], 'delay': -1}):
            self.req('api/positions', bad, code=400)
        self.assertIsNone(self.wire.nodes[0]['target'])
        # An unlocked position servo receives the requested target first, then
        # torque is enabled and lock is confirmed in the same operation.
        self.wire.nodes[2]['position'] = 510
        result = self.req('api/positions', {'servos': [{'id': 0, 'position': 700}, {'id': 2, 'position': 300}], 'delay': 100})
        self.assertEqual(result['moved'], [0, 2])
        self.assertTrue(self.wire.nodes[2]['locked'])
        self.assertEqual((self.wire.nodes[0]['target'][1], self.wire.nodes[2]['target'][1]), (700, 300))
        self.assertEqual((self.wire.nodes[2]['target'][0], self.wire.nodes[2]['target'][3]), (510, 100))
        self.assertEqual(self.wire.nodes[2]['armed'], None)

    def test_legacy_single_capture_and_bulk(self):
        self.req('scan_servos', {'start':0,'end':2}, 'GET')
        self.assertEqual(self.req('bulk_lock')['locked_servos'], 3)
        self.wire.nodes[1]['position'] = 0
        self.req('save_action', method='GET')
        self.assertEqual(self.req('get_actions', method='GET')['actions'][0]['servos'][1]['position'], 0)
        pending = self.req('execute_action', {'index':0})
        pending.step()
        wait = pending.step()
        self.assertIsInstance(wait, WaitReply)
        self.req('api/stop')
        self.assertEqual(wait.result()[1], 409)


if __name__ == '__main__':
    unittest.main()
