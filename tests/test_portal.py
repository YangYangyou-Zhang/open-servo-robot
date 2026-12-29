"""ESP captive-portal helpers: DNS hijack answers and HTTP redirect routing."""
import asyncio
import http.client
import json
import socket
import struct
import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src/mpy'))
import main
import portal


def dns_query(name, qtype=1, ident=0x1234, flags=0x0100):
    labels = b''.join(bytes((len(part),)) + part.encode() for part in name.split('.')) + b'\x00'
    return struct.pack('!HHHHHH', ident, flags, 1, 0, 0, 0) + labels + struct.pack('!HH', qtype, 1)


def free_port(kind=socket.SOCK_STREAM):
    with socket.socket(socket.AF_INET, kind) as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


class FakeAPI:
    def dispatch(self, path, method, args, raw, content_type):
        if path == 'api/status':
            return {'ok': True, 'method': method}, 200
        if path == 'legacy':
            return {'legacy': True}, 200
        return {'error': '接口不存在'}, 404


class PortalHTTPTests(unittest.TestCase):
    def start_app(self, portal_origin):
        port = free_port()
        loop = asyncio.new_event_loop()
        app = main.make_app(FakeAPI(), portal_origin)
        thread = threading.Thread(target=self._serve, args=(loop, app, port), daemon=True)
        thread.start()
        for _ in range(150):
            try:
                status, _, _ = self.request(port, '/api/status')
                if status == 200:
                    break
            except OSError:
                time.sleep(0.02)
        else:
            self.fail('Microdot test server did not start')
        def stop():
            loop.call_soon_threadsafe(app.shutdown)
            thread.join(2)
            if thread.is_alive():
                loop.call_soon_threadsafe(loop.stop)
                thread.join(2)
            try:
                loop.close()
            except RuntimeError:
                pass
        self.addCleanup(stop)
        return port

    @staticmethod
    def _serve(loop, app, port):
        asyncio.set_event_loop(loop)
        task = loop.create_task(app.start_server(host='127.0.0.1', port=port))
        try:
            loop.run_until_complete(task)
        except (asyncio.CancelledError, RuntimeError):
            pass

    @staticmethod
    def request(port, path, method='GET', headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
        try:
            connection.request(method, path, headers=headers or {})
            response = connection.getresponse()
            return response.status, {k.lower(): v for k, v in response.getheaders()}, response.read()
        finally:
            connection.close()

    def test_ap_mode_redirects_unknown_get_but_keeps_api_and_legacy(self):
        port = self.start_app('http://192.168.4.1/')
        for path in ('/generate_204', '/hotspot-detect.html?x=1', '/connecttest.txt', '/ncsi.txt', '/random/path'):
            with self.subTest(path=path):
                status, headers, _ = self.request(port, path)
                self.assertEqual(status, 302)
                self.assertEqual(headers['location'], 'http://192.168.4.1/')
                self.assertEqual(headers['cache-control'], 'no-store')
        status, headers, body = self.request(port, '/api/status')
        self.assertEqual(status, 200)
        self.assertNotIn('location', headers)
        self.assertEqual(json.loads(body), {'ok': True, 'method': 'GET'})
        status, headers, body = self.request(port, '/api/missing')
        self.assertEqual(status, 404)
        self.assertNotIn('location', headers)
        self.assertEqual(json.loads(body), {'error': '接口不存在'})
        status, headers, body = self.request(port, '/legacy')
        self.assertEqual(status, 200)
        self.assertNotIn('location', headers)
        self.assertEqual(json.loads(body), {'legacy': True})
        status, headers, _ = self.request(port, '/unknown', 'POST')
        self.assertEqual(status, 404)
        self.assertNotIn('location', headers)
        status, headers, _ = self.request(port, '/api/status', headers={'Sec-Fetch-Site': 'cross-site'})
        self.assertEqual(status, 403)
        self.assertNotIn('location', headers)
        status, headers, _ = self.request(port, '/generate_204', 'HEAD')
        self.assertEqual(status, 403)
        self.assertNotIn('location', headers)

    def test_without_portal_unknown_paths_stay_404(self):
        port = self.start_app(None)
        status, headers, _ = self.request(port, '/generate_204')
        self.assertEqual(status, 404)
        self.assertNotIn('location', headers)
        status, headers, _ = self.request(port, '/api/status')
        self.assertEqual(status, 200)
        self.assertNotIn('location', headers)


class PortalDNSTests(unittest.TestCase):
    def test_a_query_returns_ap_address_and_echoes_question(self):
        query = dns_query('connectivitycheck.gstatic.com')
        reply = portal.dns_reply(query, '192.168.4.1')
        self.assertEqual(reply[:2], query[:2])
        self.assertEqual(reply[2:4], b'\x81\x80')
        self.assertEqual(struct.unpack('!HHHH', reply[4:12]), (1, 1, 0, 0))
        question_end = len(query)
        self.assertEqual(reply[12:question_end], query[12:])
        self.assertEqual(reply[question_end:], bytes.fromhex('c00c000100010000003c0004c0a80401'))

    def test_non_a_and_non_rd_queries(self):
        for qtype in (28, 65, 255):
            reply = portal.dns_reply(dns_query('example.com', qtype), '192.168.4.1')
            self.assertEqual(struct.unpack('!HHHH', reply[4:12]), (1, 0, 0, 0), qtype)
            self.assertEqual(reply[12:], dns_query('example.com', qtype)[12:])
        reply = portal.dns_reply(dns_query('example.com', flags=0), '10.0.0.7')
        self.assertEqual(reply[2:4], b'\x80\x80')
        self.assertEqual(reply[-4:], b'\x0a\x00\x00\x07')

    def test_invalid_or_response_packets_are_ignored(self):
        good = dns_query('example.com')
        self.assertIsNone(portal.dns_reply(b'', '192.168.4.1'))
        self.assertIsNone(portal.dns_reply(good[:11], '192.168.4.1'))
        self.assertIsNone(portal.dns_reply(b'\x12\x34\x81\x80' + good[4:], '192.168.4.1'))
        self.assertIsNone(portal.dns_reply(b'\x12\x34\x09\x00' + good[4:], '192.168.4.1'))
        self.assertIsNone(portal.dns_reply(good[:4] + b'\x00\x02' + good[6:], '192.168.4.1'))
        self.assertIsNone(portal.dns_reply(good[:4] + b'\x00\x00' + good[6:], '192.168.4.1'))
        self.assertIsNone(portal.dns_reply(good[:-20], '192.168.4.1'))
        self.assertIsNone(portal.dns_reply(good[:12] + b'\xc0\x0c\x00\x01\x00\x01', '192.168.4.1'))
        self.assertIsNone(portal.dns_reply(good[:-1], '192.168.4.1'))
        with self.assertRaises(ValueError):
            portal.dns_reply(good, 'not-an-ip')
        with self.assertRaises(ValueError):
            portal.ipv4_bytes('256.1.1.1')
        with self.assertRaises(ValueError):
            portal.ipv4_bytes('01.2.3.4')

    def test_urls(self):
        self.assertEqual(portal.portal_url('192.168.4.1'), 'http://192.168.4.1/')
        self.assertEqual(portal.portal_url('192.168.4.1', 80), 'http://192.168.4.1/')
        self.assertEqual(portal.portal_url('192.168.4.1', 8080), 'http://192.168.4.1:8080/')

    def test_udp_server_answers_real_query_and_survives_bad_packet(self):
        port = free_port(socket.SOCK_DGRAM)
        ready = threading.Event()
        loop = asyncio.new_event_loop()
        box = {}

        def run():
            asyncio.set_event_loop(loop)
            async def serve():
                ready.set()
                await portal.dns_server('192.168.4.1', port)
            task = loop.create_task(serve())
            box['task'] = task
            try:
                loop.run_until_complete(task)
            except (asyncio.CancelledError, RuntimeError):
                pass
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        def stop():
            task = box.get('task')
            if task and not loop.is_closed():
                loop.call_soon_threadsafe(task.cancel)
            thread.join(2)
            if thread.is_alive():
                loop.call_soon_threadsafe(loop.stop)
                thread.join(2)
            try:
                loop.close()
            except RuntimeError:
                pass
        self.addCleanup(stop)
        self.assertTrue(ready.wait(2))
        client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(client.close)
        client.settimeout(0.2)
        query = dns_query('portal.test', ident=0x4321)
        reply = None
        for _ in range(80):
            client.sendto(b'\x00\x01', ('127.0.0.1', port))  # malformed, must be ignored
            client.sendto(query, ('127.0.0.1', port))
            try:
                reply, _ = client.recvfrom(512)
                break
            except socket.timeout:
                time.sleep(0.02)
        self.assertIsNotNone(reply, 'DNS server did not answer')
        self.assertEqual(reply[:2], b'\x43\x21')
        self.assertEqual(reply[-4:], bytes((192, 168, 4, 1)))


if __name__ == '__main__':
    unittest.main()
