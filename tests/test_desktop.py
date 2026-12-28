import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from serial import SerialException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/desktop'))
from desktop import create_app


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

    def test_request_limits_and_no_legacy_head_side_effects(self):
        self.assertEqual(self.client.head('/execute_all_actions').status_code, 403)
        self.assertEqual(self.client.get('/execute_all_actions', headers={'Sec-Fetch-Site': 'cross-site'}).status_code, 403)
        self.assertEqual(self.client.post('/api/chunk', data=b'x' * 16385).status_code, 413)
        self.assertEqual(self.client.get('/api/status').headers['Cache-Control'], 'no-store')


if __name__ == '__main__':
    unittest.main()
