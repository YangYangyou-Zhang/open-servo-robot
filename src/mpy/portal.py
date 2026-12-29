"""DNS and URL helpers for the ESP32 soft-AP captive portal."""
import asyncio
import socket

DNS_PORT = 53
DNS_TTL = 60

try:
    from asyncio import sleep_ms as _sleep_ms

    async def _pause():
        await _sleep_ms(20)
except ImportError:  # CPython test runner
    async def _pause():
        await asyncio.sleep(0.02)


def portal_url(address, port=80):
    """Return the absolute page URL for the board's access point."""
    return 'http://' + address + ('' if port == 80 else ':' + str(port)) + '/'


def ipv4_bytes(address):
    parts = address.split('.')
    if len(parts) != 4:
        raise ValueError('IPv4 address required')
    data = bytearray(4)
    for index, part in enumerate(parts):
        value = int(part)
        if value < 0 or value > 255 or str(value) != part:
            raise ValueError('IPv4 address required')
        data[index] = value
    return bytes(data)


def dns_reply(query, address):
    """Answer one DNS question with the AP address, or return None to ignore it.

    A queries receive an A record for ``address``. Other query types receive an
    empty NOERROR response so clients fall back to IPv4 instead of waiting.
    """
    data = bytes(query)
    if len(data) < 12:
        return None
    flags = (data[2] << 8) | data[3]
    if flags & 0x8000 or ((flags >> 11) & 0x0F):
        return None
    if ((data[4] << 8) | data[5]) != 1:
        return None
    pos = 12
    while True:
        if pos >= len(data):
            return None
        size = data[pos]
        if size == 0:
            pos += 1
            break
        if size & 0xC0:
            return None
        pos += 1 + size
        if pos > len(data):
            return None
    if pos + 4 > len(data):
        return None
    qtype = (data[pos] << 8) | data[pos + 1]
    qclass = (data[pos + 2] << 8) | data[pos + 3]
    question = data[12:pos + 4]
    answer = b''
    count = 0
    if qtype == 1 and qclass == 1:
        answer = (b'\xc0\x0c\x00\x01\x00\x01' + bytes((0, 0, 0, DNS_TTL))
                  + b'\x00\x04' + ipv4_bytes(address))
        count = 1
    header = (data[0:2] + bytes((0x80 | ((flags >> 8) & 0x01), 0x80, 0, 1,
                                 (count >> 8) & 0xFF, count & 0xFF, 0, 0, 0, 0)))
    return header + question + answer


async def dns_server(address, port=DNS_PORT):
    """Resolve every IPv4 DNS query to the AP address while the board serves AP."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        try:
            sock.bind(('0.0.0.0', port))
        except OSError as exc:
            print('Captive portal DNS unavailable:', exc)
            return
        sock.setblocking(False)
        print('Captive portal DNS', address)
        while True:
            try:
                query, client = sock.recvfrom(512)
            except OSError:
                await _pause()
                continue
            try:
                reply = dns_reply(query, address)
                if reply:
                    sock.sendto(reply, client)
            except (OSError, ValueError):
                pass
    finally:
        try:
            sock.close()
        except OSError:
            pass
