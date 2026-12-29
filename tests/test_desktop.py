import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from serial import SerialException
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/desktop'))
from desktop import create_app
from sim_uart import SimUART


class FlakySerial(SimUART):
    def __init__(self):
        super().__init__([1, 2])
        self.broken = False
        self.closed = False

    def any(self):
        if self.broken:
            raise SerialException('unplugged')
        return super().any()

    def write(self, data):
        if self.broken:
            raise SerialException('unplugged')
        return super().write(data)

    def close(self):
        self.closed = True


class DesktopTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        app = create_app(folder.name)
        self.runtime = app.extensions['servo']
        self.addCleanup(self.runtime.close)
        self.client = app.test_client()

    def status(self):
        return self.client.get('/api/status').get_json()

    def test_switch_bus_invalidates_commands_and_old_selection(self):
        before = self.status()
        self.assertFalse(before['connected'])
        self.assertFalse(before['simulated'])
        self.runtime.api.draft = [{'delay': 100, 'servos': [{'id': 1, 'position': 100, 'mode': 0}]}]
        result = self.client.post('/api/connect', json={'port': 'SIM', 'control_id': before['control_id']})
        self.assertTrue(result.get_json()['simulated'])
        old = self.client.post('/api/position', json={'control_id': before['control_id'], 'id': 1, 'position': 0})
        self.assertEqual(old.status_code, 409)
        self.assertEqual(self.client.post('/api/play', json={}).status_code, 400)
        self.assertIsNone(self.runtime.api.player.bus.uart.nodes[1]['target'])

    def test_open_failure_does_not_leave_stale_simulator(self):
        self.client.post('/api/connect', json={'port': 'SIM'})
        self.runtime.api.ports = lambda: ['TEST-PORT']
        with patch('desktop.Serial', side_effect=SerialException('offline')):
            failed = self.client.post('/api/connect', json={'port': 'TEST-PORT'})
            self.assertEqual(failed.status_code, 503)
        st = self.status()
        self.assertFalse(st['connected'] or st['simulated'])
        self.assertEqual(self.client.post('/api/scan', json={}).status_code, 409)

    def test_ports_and_explicit_reconnect_after_disconnect(self):
        uarts = []
        def factory(port, baud, **options):
            uarts.append(FlakySerial())
            return uarts[-1]
        record = SimpleNamespace(device='COM77', description='USB-SERIAL CH340 (COM77)')
        with patch('desktop.comports', return_value=[record]), patch('desktop.Serial', side_effect=factory):
            listing = self.client.get('/api/ports').get_json()
            self.assertEqual(listing, {'ports': ['COM77'], 'port_details': [{'device': 'COM77', 'description': 'USB-SERIAL CH340'}]})
            first = self.client.post('/api/connect', json={'port': 'COM77', 'baudrate': 115200})
            self.assertEqual(first.status_code, 200, first.get_json())
            before_id = first.get_json()['control_id']
            scanned = self.client.post('/api/scan', json={'start': 1, 'end': 2})
            self.assertEqual([s['id'] for s in scanned.get_json()['servos']], [1, 2])

            # Explicit reconnect must replace a live handle, even with the same settings.
            second = self.client.post('/api/connect', json={'port': 'COM77', 'baudrate': 115200})
            self.assertEqual(second.status_code, 200)
            self.assertEqual(len(uarts), 2)
            self.assertTrue(uarts[0].closed)
            self.assertNotEqual(before_id, second.get_json()['control_id'])
            self.assertEqual(self.client.post('/api/scan', json={}).status_code, 200)

            moved = self.client.post('/api/position', json={'id': 1, 'position': 700, 'delay': 500})
            self.assertEqual(moved.status_code, 200)
            old_player = self.runtime.api.player
            uarts[-1].broken = True
            failed = self.client.post('/api/scan', json={'start': 1, 'end': 2})
            self.assertEqual(failed.status_code, 503)
            reconnected = self.client.post('/api/connect', json={'port': 'COM77', 'baudrate': 115200})
            self.assertEqual(reconnected.status_code, 200, reconnected.get_json())
            self.assertEqual(len(uarts), 3)
            self.assertTrue(uarts[1].closed)
            self.assertIsNotNone(old_player.error)
            st = self.status()
            self.assertTrue(st['connected'])
            self.assertIsNone(st['error'])
            self.assertEqual(st['state'], 'idle')
            scanned = self.client.post('/api/scan', json={'start': 1, 'end': 2})
            self.assertEqual(scanned.status_code, 200)
            self.assertEqual([s['id'] for s in scanned.get_json()['servos']], [1, 2])

    def test_request_limits_and_no_legacy_head_side_effects(self):
        self.assertEqual(self.client.head('/execute_all_actions').status_code, 403)
        self.assertEqual(self.client.get('/execute_all_actions', headers={'Sec-Fetch-Site': 'cross-site'}).status_code, 403)
        self.assertEqual(self.client.post('/api/chunk', data=b'x' * 16385).status_code, 413)
        self.assertEqual(self.client.get('/api/status').headers['Cache-Control'], 'no-store')


if __name__ == '__main__':
    unittest.main()
