"""Exercise live position entry, batch moves, telemetry, port labels and narrow layouts.
Starts an isolated simulator; never opens a physical serial device.
"""
import argparse
import json
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src/desktop'))
from desktop import create_app


def exercise(output, channel):
    output.mkdir(exist_ok=False, parents=True)
    folder = tempfile.TemporaryDirectory()
    app = create_app(folder.name, simulate=True)
    runtime = app.extensions['servo']
    server = make_server('127.0.0.1', 0, app, threaded=True)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    base = 'http://127.0.0.1:%d/' % server.server_port
    errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=channel, headless=True, args=['--no-proxy-server'])
            page = browser.new_page(viewport={'width': 1400, 'height': 950})
            page.set_default_timeout(12000)
            page.on('pageerror', lambda err: errors.append(str(err)))
            locate = page.locator
            page.goto(base)
            expect(locate('#connectionTag')).to_contain_text('模拟')
            locate('#scanEnd').fill('2')
            locate('#scan').click()
            expect(locate('#servoCount')).to_have_text('2 台')
            locate('#moveDelay').fill('200')
            nodes = runtime.api.player.bus.uart.nodes
            def observed(sid):
                runtime.api.player.bus.uart._update(nodes[sid])
                return nodes[sid]['position']
            # Unlocked capture is refused; locking reads live angles first and
            # keeps a manually posed unlocked servo at its measured position.
            locate('#unlock').click()
            expect(locate('#toastText')).to_contain_text('已解锁 2 台')
            expect(locate('#captureHint')).to_contain_text('请先锁定')
            locate('#capture').click()
            expect(locate('#toastText')).to_contain_text('请先锁定')
            expect(locate('#frameCount')).to_have_text('0 帧')
            nodes[1]['position'] = 180
            nodes[1]['target'] = None
            locate('#lock').click()
            expect(locate('#toastText')).to_contain_text('已锁定 2 台')
            assert locate('[aria-label="舵机 1 目标位置"]').input_value() == '180'
            assert observed(1) == 180, nodes[1]
            # Live timing controls are editable and actually change scheduling.
            assert locate('#liveInterval').input_value() == '85'
            assert locate('#liveSettle').input_value() == '350'
            locate('#liveInterval').fill('600')
            locate('#liveSettle').fill('650')
            position_requests = []
            page.on('request', lambda request: position_requests.append(time.monotonic())
                    if request.method == 'POST' and request.url.endswith('/api/positions') else None)
            slider = locate('[aria-label="舵机 1 目标位置滑块"]')
            assert locate('#controlHint').inner_text().find('持续下发') >= 0
            # Dragging sends immediately, then coalesces trailing input.
            for target in (560, 610, 690):
                slider.evaluate('(el,value) => { el.value = String(value); el.dispatchEvent(new Event("input", {bubbles:true})); }', target)
                page.wait_for_timeout(120)
            assert len(position_requests) == 1, position_requests
            assert nodes[1]['target'] is not None, nodes[1]
            page.wait_for_timeout(750)
            assert observed(1) == 690, nodes[1]
            expect(locate('[data-pos-mark="1"]')).to_contain_text('已发送目标 690')
            # Numeric typing waits the configured 650 ms and does not send digits.
            number = locate('[aria-label="舵机 1 目标位置"]')
            number.fill('')
            number.press_sequentially('730', delay=40)
            page.wait_for_timeout(450)
            assert observed(1) == 690, nodes[1]
            page.wait_for_timeout(650)
            assert observed(1) == 730, nodes[1]
            # Record immediately after a new slider target: capture flushes the
            # pending command and waits for the requested movement duration.
            slider.evaluate('(el) => { el.value = "410"; el.dispatchEvent(new Event("input", {bubbles:true})); }')
            locate('#capture').click()
            expect(locate('#frameCount')).to_have_text('1 帧', timeout=12000)
            data = page.evaluate('JSON.parse(localStorage.getItem("open-servo-robot.v0.2.draft")).actions')
            assert data[0]['servos'][0]['position'] == 410, (data, nodes[1])
            # Move all works directly from unlocked servos: target first, then
            # automatic torque on. The edited goals remain and become locked.
            locate('#unlock').click()
            expect(locate('#toastText')).to_contain_text('已解锁 2 台')
            second = locate('[aria-label="舵机 2 目标位置"]')
            first = locate('[aria-label="舵机 1 目标位置"]')
            first.fill('620')
            second.fill('340')
            page.wait_for_timeout(500)
            assert observed(1) == 410 and observed(2) == 500, (nodes[1], nodes[2])
            expect(locate('#moveAll')).to_be_enabled()
            locate('#moveAll').click()
            expect(locate('#toastText')).to_contain_text('2 台位置模式舵机')
            page.wait_for_timeout(350)
            assert observed(1) == 620 and observed(2) == 340, (nodes[1], nodes[2])
            expect(locate('.unit').filter(has=locate('input[data-choice="1"]'))).to_contain_text('已锁定')
            expect(locate('#captureHint')).not_to_contain_text('请先锁定')
            # Automatic telemetry updates without scan/read, including temp and voltage.
            nodes[1]['vin'] = 8123
            nodes[1]['temp'] = 43
            card = locate('.unit').filter(has=locate('input[data-choice="1"]'))
            expect(card).to_contain_text('8.12 V', timeout=9000)
            expect(card).to_contain_text('43 ℃', timeout=9000)
            expect(card).to_contain_text('实测位置 620', timeout=9000)
            # Simulate adapter metadata and verify port text is rendered next to COM.
            page.route('**/api/ports', lambda route: route.fulfill(status=200, content_type='application/json',
                body=json.dumps({'ports': ['COM17'], 'port_details': [{'device': 'COM17', 'description': 'USB-SERIAL CH340'}]})))
            locate('#refreshPorts').click()
            expect(locate('#port option[value="COM17"]')).to_have_text('COM17 · USB-SERIAL CH340')
            # Every card remains in the single-column layout when narrowed.
            for width,height in ((800,1000),(390,844),(320,680)):
                page.set_viewport_size({'width': width, 'height': height})
                page.wait_for_timeout(150)
                boxes = {}
                for panel in ('bus','recorder','sequence','library'):
                    box = locate('#' + panel).bounding_box()
                    assert box and box['width'] > 200 and box['height'] > 30, (width, panel, box)
                    boxes[panel] = box
                    assert locate('#' + panel).is_visible()
                assert boxes['sequence']['y'] > boxes['recorder']['y'] > boxes['bus']['y'], boxes
                assert boxes['library']['y'] > boxes['sequence']['y'], boxes
                assert abs(boxes['bus']['x'] - boxes['sequence']['x']) < 2, boxes
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
                page.screenshot(path=str(output / ('narrow-%d.png' % width)), full_page=True)
            page.set_viewport_size({'width': 1400, 'height': 950})
            page.wait_for_timeout(150)
            assert locate('#sequence').bounding_box()['x'] > locate('#bus').bounding_box()['x']
            assert locate('.tabs').is_hidden()
            # zh <-> en language switching updates static and dynamic UI,
            # persists across reloads, and leaves no untranslated visible text.
            locate('[data-lang="en"]').click()
            expect(locate('#busTitle')).to_have_text('Servo control')
            expect(locate('#recorder h2')).to_have_text('Record pose')
            expect(locate('#sequenceTitle')).to_have_text('Action sequence')
            expect(locate('#libraryTitle')).to_have_text('Device files')
            expect(locate('#connectionTag')).to_have_text('Sim · connected')
            expect(locate('#stop')).to_contain_text('Stop')
            expect(locate('#scan')).to_contain_text('Scan')
            expect(locate('#servoCount')).to_have_text('2 servos')
            expect(locate('#frameCount')).to_have_text('1 frames')
            expect(locate('[aria-label="Servo 1 target position"]')).to_be_visible()
            assert page.evaluate('document.documentElement.lang') == 'en'
            assert page.evaluate('localStorage.getItem("open-servo-robot.lang")') == 'en'
            assert page.title() == 'Servo Console · v0.2'
            assert locate('#draftName').input_value() == 'My Action'
            bad = [line for line in page.locator('body').inner_text().splitlines()
                   if line.strip() and line.strip() != '中' and re.search('[一-鿿]', line)]
            assert not bad, bad
            if locate('#toast').is_visible():
                locate('#dismiss').click()
            page.screenshot(path=str(output / 'en-1400.png'))
            page.set_viewport_size({'width': 320, 'height': 680})
            page.wait_for_timeout(150)
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path=str(output / 'en-320.png'), full_page=True)
            page.set_viewport_size({'width': 1400, 'height': 950})
            page.reload()
            expect(locate('#connectionTag')).to_have_text('Sim · connected')
            expect(locate('#busTitle')).to_have_text('Servo control')
            assert page.evaluate('document.documentElement.lang') == 'en'
            assert page.evaluate('localStorage.getItem("open-servo-robot.lang")') == 'en'
            locate('#newFrame').click()
            expect(locate('#dialogTitle')).to_have_text('New action frame')
            expect(locate('#confirm')).to_have_text('Append')
            expect(locate('#cancel')).to_have_text('Cancel')
            locate('#cancel').click()
            locate('#scanEnd').fill('2')
            locate('#scan').click()
            expect(locate('#servoCount')).to_have_text('2 servos')
            expect(locate('[aria-label="Servo 1 target position"]')).to_be_visible()
            locate('#unlock').click()
            expect(locate('#toastText')).to_contain_text('Unlocked 2 servos')
            locate('#capture').click()
            expect(locate('#toastText')).to_contain_text('Lock the selected servos before recording.')
            locate('[data-lang="zh"]').click()
            expect(locate('#busTitle')).to_have_text('舵机控制')
            expect(locate('[aria-label="舵机 1 目标位置"]')).to_be_visible()
            assert page.evaluate('document.documentElement.lang') == 'zh-CN'
            assert page.evaluate('localStorage.getItem("open-servo-robot.lang")') == 'zh'
            assert page.title() == '舵机控制台 · v0.2'
            assert not errors, errors
            print('lock guard/live-angle refresh, editable timing, slider throttle, numeric settle, capture flush/settle, move-all, telemetry, port labels, narrow layout and zh/en switch OK')
            browser.close()
    finally:
        server.shutdown()
        worker.join(3)
        runtime.close()
        folder.cleanup()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--channel', default='msedge')
    args = parser.parse_args()
    exercise(args.output, args.channel)
