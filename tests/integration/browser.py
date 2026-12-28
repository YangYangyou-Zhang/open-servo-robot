"""Exercise the real offline UI. Use an idle simulator with no other sessions."""
import argparse
import json
from pathlib import Path
import secrets
import requests
from playwright.sync_api import expect, sync_playwright


def exercise(base, mobile, output, channel):
    http = requests.Session()
    http.trust_env = False
    root = base.rstrip('/') + '/'
    url = root + 'api/'
    st = http.get(url + 'status', timeout=8).json()
    if not st['simulated'] or st['state'] not in ('idle', 'done', 'stopped') or st['preparing']:
        raise RuntimeError('Requires an idle simulator')
    name = '示教练习_' + secrets.token_hex(3)
    filename = name + '.json'
    assert filename not in http.get(url + 'files', timeout=90).json()['files']
    output.mkdir(exist_ok=False, parents=True)
    errors, requests_seen = [], []
    size = {'width': 390, 'height': 844} if mobile else {'width': 1400, 'height': 950}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=channel, headless=True, args=['--no-proxy-server'])
        page = browser.new_page(viewport=size, device_scale_factor=2, has_touch=mobile,
                                is_mobile=mobile, accept_downloads=True)
        page.set_default_timeout(15000)
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.on('response', lambda r: requests_seen.append((r.status, r.url.split('/api/')[-1])))
        locate = page.locator

        def tab(view):
            if mobile:
                locate('button[data-view="' + view + '"]').click()

        def screenshot(label):
            page.evaluate('window.scrollTo(0,0)')
            if locate('#toast').is_visible():
                locate('#dismiss').click()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path=str(output / (label + '.png')))

        def draft():
            return page.evaluate('JSON.parse(localStorage.getItem("open-servo-robot.v0.2.draft")).actions')

        try:
            page.goto(root)
            expect(locate('#connectionTag')).to_contain_text('模拟', timeout=15000)
            locate('#scanEnd').fill('2')
            locate('#scan').click()
            expect(locate('#servoCount')).to_have_text('2 台')
            locate('#unlock').click()
            locate('#lock').click()
            locate('#moveDelay').fill('80')
            position = locate('[aria-label="舵机 1 目标位置"]')
            position.fill('0')
            position.press('Enter')
            page.wait_for_timeout(320)
            locate('[aria-label="舵机 2 模式"]').select_option('1')
            speed = locate('[aria-label="舵机 2 设定速度"]')
            speed.fill('-100')
            jog = locate('.jog')
            jog.scroll_into_view_if_needed()
            jog.hover()
            page.mouse.down()
            page.wait_for_timeout(650)
            page.mouse.up()
            expect(jog).to_have_text('按住点动')
            locate('#delay').fill('2400')
            locate('#hold').fill('90')
            locate('#capture').click()
            expect(locate('#frameCount')).to_have_text('1 帧')
            assert draft()[0] == {'delay': 2400, 'hold_ms': 90, 'servos': [
                {'id': 1, 'mode': 0, 'position': 0}, {'id': 2, 'mode': 1, 'speed': -100}]}
            # Change the simulated mode behind the UI. Failed sampling must
            # leave the first frame intact and report the failed servo ID.
            original = draft()
            for mode in (0, 1):
                r = http.post(url + 'mode', json={'control_id': st['control_id'], 'id': 2, 'mode': mode}, timeout=8)
                r.raise_for_status()
                if mode == 0:
                    locate('#capture').click()
                    expect(locate('#toastText')).to_contain_text('ID 2')
                    assert draft() == original
            position.fill('640')
            position.press('Enter')
            page.wait_for_timeout(350)
            speed.fill('45')
            locate('#delay').fill('650')
            locate('#capture').click()
            expect(locate('#frameCount')).to_have_text('2 帧')
            assert draft()[1]['servos'][0]['position'] == 640
            screenshot('controls')
            tab('actions')
            screenshot('actions')
            for step in ('copy', 'up', 'down', 'edit', 'confirm'):
                locate('#' + step).click()
            locate('#draftName').fill(name)
            locate('#save').click()
            expect(locate('#files')).to_contain_text(filename, timeout=15000)
            with page.expect_download() as download:
                locate('#export').click()
            download.value.save_as(output / 'export.json')
            data = json.loads((output / 'export.json').read_bytes())
            assert data['metadata']['total_actions'] == 3 and data['actions'] == draft()
            locate('#playDraft').click()
            locate('#pause').click()
            expect(locate('#pause')).to_contain_text('继续')
            locate('#pause').click()
            expect(locate('#pause')).to_contain_text('暂停')
            locate('#stop').click()
            expect(locate('#playState')).to_contain_text('已停止', timeout=8000)
            expect(locate('#playDraft')).to_be_enabled()
            page.reload()
            expect(locate('#frameCount')).to_have_text('3 帧')
            assert draft() == data['actions']
            tab('files')
            expect(locate('#files')).to_contain_text(filename, timeout=15000)
            screenshot('files')
            assert requests_seen.count((200, 'jog')) >= 2 and (200, 'jog_end') in requests_seen
            assert (400, 'capture') in requests_seen and not errors, (requests_seen, errors)
            print(st['platform'], size, 'jog, zero, partial capture rejection, edit, save, export, playback and restore OK')
        except Exception:
            page.screenshot(path=str(output / 'error.png'))
            print('Recent responses', requests_seen[-12:], errors)
            raise
        finally:
            browser.close()
            if http.get(url + 'status', timeout=5).json()['simulated']:
                http.post(url + 'stop', json={}, timeout=8).raise_for_status()
                if filename in http.get(url + 'files', timeout=15).json()['files']:
                    http.post(url + 'delete', json={'name': filename}, timeout=8).raise_for_status()
            http.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    parser.add_argument('output', type=Path, help='new directory for screenshots and exported JSON')
    parser.add_argument('--mobile', action='store_true')
    parser.add_argument('--channel', default='msedge')
    args = parser.parse_args()
    exercise(args.url, args.mobile, args.output, args.channel)
