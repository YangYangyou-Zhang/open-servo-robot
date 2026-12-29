"""Deterministic LX-225 bus for the bench. Never touches GPIO or serial ports."""
from LX225BusServo_mi import packet, word, signed, ticks_ms, ticks_diff


class SimUART:
    def __init__(self, ids=range(1, 11), echo=True):
        self.echo = echo
        self.rx = bytearray()
        self.nodes = {}
        for i in ids:
            self.nodes[i] = dict(position=500, speed=0, mode=0, locked=True,
                                 target=None, pending=None, armed=None, temp=25+i % 5, vin=7400)

    def any(self):
        return len(self.rx)

    def read(self, n):
        r = self.rx[:n]
        self.rx = self.rx[n:]
        return r or None

    def _update(self, node):
        if node['target'] is not None:
            start, dest, when, duration = node['target']
            age = ticks_diff(ticks_ms(), when)
            if age >= duration:
                node.update(position=dest, target=None)
            else:
                node['position'] = start + (dest - start) * age // duration

    def write(self, data):
        assert data[:2] == b'UU' and (sum(data[2:]) & 255) == 255
        assert len(data) == data[3] + 3
        if self.echo:
            self.rx.extend(data)
        sid, cmd, arg = data[2], data[4], data[5:-1]
        for i in list(self.nodes) if sid == 254 else (sid,):
            if i not in self.nodes:
                continue
            node = self.nodes[i]
            self._update(node)
            answer = None
            if cmd == 14:
                answer = (i,)
            elif cmd == 13:
                self.nodes[arg[0]] = self.nodes.pop(i)
            elif cmd == 28:
                answer = word(node['position'])
            elif cmd == 27:
                answer = word(node['vin'])
            elif cmd == 26:
                answer = (node['temp'],)
            elif cmd == 30:
                answer = (node['mode'], 0) + word(node['speed'])
            elif cmd == 29:
                assert arg[1] == 0
                node.update(mode=arg[0], speed=signed(arg[2], arg[3]), target=None, armed=None)
            elif cmd == 32:
                answer = (int(node['locked']),)
            elif cmd == 31:
                node['locked'] = bool(arg[0])
                if not arg[0]:
                    node.update(target=None, speed=0, armed=None)
                elif node['armed'] is not None:
                    if not node['mode']:
                        dest, duration = node['armed']
                        node['target'] = (node['position'], dest, ticks_ms(), duration)
                    node['armed'] = None
            elif cmd == 12:
                node.update(target=None, armed=None)
            elif cmd == 8 and node['pending'] is not None:
                dest, duration = node['pending']
                answer = word(dest) + word(duration)
            elif cmd in (1, 7, 11):
                if cmd != 11:
                    node['pending'] = (signed(*arg[:2]), signed(*arg[2:]))
                if cmd != 7 and node['pending'] is not None:
                    dest, duration = node['pending']
                    node['pending'] = None
                    if node['locked'] and not node['mode']:
                        node['armed'] = None
                        node['target'] = (node['position'], dest, ticks_ms(), duration)
                    elif cmd == 1 and not node['mode']:
                        node['target'] = None
                        node['armed'] = (dest, duration)
            if answer is not None:
                self.rx.extend(packet(i, cmd, answer))
        return len(data)
