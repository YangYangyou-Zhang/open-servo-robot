"""Keep every UI translation key covered by the English dictionary."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CJK = re.compile('[一-鿿]')


def t_keys(script):
    """Collect string literals containing CJK inside every t(...) call."""
    keys = set()
    i = 0
    while True:
        match = re.search(r'\bt\(', script[i:])
        if not match:
            break
        j = i + match.end()
        start = j
        depth, quote, escaped = 1, None, False
        while j < len(script) and depth:
            ch = script[j]
            if quote:
                if escaped:
                    escaped = False
                elif ch == '\\':
                    escaped = True
                elif ch == quote:
                    quote = None
            elif ch in "'\"`":
                quote = ch
            elif ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
            j += 1
        argument = script[start:j - 1]
        for literal in re.findall(r"'([^']*)'", argument) + re.findall(r'"([^"]*)"', argument):
            if CJK.search(literal):
                keys.add(literal)
        i = j
    return keys


class UII18nTests(unittest.TestCase):
    def test_english_dictionary_covers_static_and_dynamic_keys(self):
        html = (ROOT / 'src/web/index.html').read_text(encoding='utf-8')
        start = html.index('const EN = {')
        end = html.index('\n};', start)
        block = html[start:end]
        declared = re.findall(r"'([^']*)'\s*:", block)
        translations = set(declared)
        self.assertEqual(len(translations), len(declared), 'duplicate EN keys')
        used = set()
        for attr in ('data-i18n', 'data-i18n-title', 'data-i18n-aria-label', 'data-i18n-placeholder'):
            used.update(re.findall(attr + r'="([^"]+)"', html))
        script = html[html.index('<script>'):]
        used.update(t_keys(script))
        # Keys used through variables rather than literal t('...') calls.
        labels = re.search(r'const labels = \{([^}]*)\}', script).group(1)
        used.update(re.findall(r"'([^']*)'", labels))
        used.update(('打开', '播放', '下载', '改名', '删除'))
        missing = sorted(key for key in used if key not in translations)
        self.assertEqual([], missing)
        self.assertGreater(len(used), 300)

    def test_language_switch_controls_and_persistence(self):
        html = (ROOT / 'src/web/index.html').read_text(encoding='utf-8')
        self.assertIn('data-lang="zh"', html)
        self.assertIn('data-lang="en"', html)
        self.assertIn("localStorage.getItem(LANG_KEY)", html)
        self.assertIn("localStorage.setItem(LANG_KEY, lang)", html)
        self.assertIn("const LANG_KEY = 'open-servo-robot.lang';", html)
        for path in ('src/desktop/index.html', 'src/mpy/index.html'):
            self.assertEqual((ROOT / path).read_text(encoding='utf-8'), html)


if __name__ == '__main__':
    unittest.main()
