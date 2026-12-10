#!/usr/bin/env python3
"""Reproduce the build 116 crash on the way to case M-01 inside the app's WebView.

Path: open the app -> dismiss the how-to video -> enter the community
neighbourhood -> skip the intro -> open the character switch sheet -> open
case M-01. Every step writes a screenshot and a uiautomator dump, and every
WebView console line the app logs is collected at the end.
"""
import os
import re
import subprocess
import sys
import time

OUT = '/tmp/out'
PKG = 'io.github.wa3ijourney.waei.mobile'
ACT = PKG + '/io.github.wa3ijourney.waei.MainActivity'
CLOSE = 'اقفل الفيديو'
os.makedirs(OUT, exist_ok=True)
summary = []


def adb(*args, timeout=90):
    try:
        return subprocess.run(['adb'] + list(args), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        print('ADB TIMEOUT: %s' % ' '.join(args), flush=True)
        return subprocess.CompletedProcess(['adb'] + list(args), 124, '', 'timeout')


def note(line):
    summary.append(line)
    print('NOTE ' + line, flush=True)


def shot(name):
    with open(os.path.join(OUT, name + '.png'), 'wb') as fh:
        subprocess.run(['adb', 'exec-out', 'screencap', '-p'], stdout=fh, timeout=60)
    print('SHOT ' + name, flush=True)


def dump(name):
    adb('shell', 'uiautomator', 'dump', '--compressed', '/sdcard/ui.xml')
    xml = adb('shell', 'cat', '/sdcard/ui.xml').stdout
    with open(os.path.join(OUT, 'ui-' + name + '.xml'), 'w', encoding='utf-8') as fh:
        fh.write(xml)
    return xml


def nodes(xml):
    out = []
    for m in re.finditer(r'<node[^>]*>', xml):
        tag = m.group(0)

        def g(k):
            mm = re.search(k + r'="([^"]*)"', tag)
            return mm.group(1) if mm else ''

        nums = [int(x) for x in re.findall(r'-?\d+', g('bounds'))]
        cx, cy = ((nums[0] + nums[2]) // 2, (nums[1] + nums[3]) // 2) if len(nums) == 4 else (-1, -1)
        out.append({'text': g('text'), 'desc': g('content-desc'), 'cx': cx, 'cy': cy})
    return out


def texts(xml):
    return [n['text'] or n['desc'] for n in nodes(xml) if (n['text'] or n['desc'])]


def tap(x, y, label=''):
    print('TAP %s %s,%s' % (label, x, y), flush=True)
    adb('shell', 'input', 'tap', str(x), str(y), timeout=30)


def tap_text(xml, needle):
    for n in nodes(xml):
        if needle in (n['text'] or '') or needle in (n['desc'] or ''):
            tap(n['cx'], n['cy'], needle)
            return True
    return False


def tap_any(xml, needles):
    for needle in needles:
        if tap_text(xml, needle):
            return needle
    return None


def main():
    adb('install', '-r', '/tmp/out/waei.apk', timeout=180)
    adb('logcat', '-c')
    adb('shell', 'svc', 'wifi', 'disable')
    adb('shell', 'svc', 'data', 'disable')
    adb('shell', 'settings', 'put', 'global', 'airplane_mode_on', '1')
    time.sleep(3)
    adb('shell', 'am', 'start', '-W', '-n', ACT)
    time.sleep(12)
    tap(926, 627, 'dismiss-cling')
    time.sleep(4)

    xml = dump('01-start')
    if not any(CLOSE in t for t in texts(xml)):
        time.sleep(8)
        xml = dump('01-start-b')
    shot('01-start')
    if tap_text(xml, CLOSE):
        time.sleep(3)
        xml = dump('02-closed')
    shot('02-closed')

    tap_any(xml, ['ادخل حي النخيل', 'ادخل على النخيل'])
    time.sleep(5)
    xml = dump('03-neighbourhood')
    for step in range(3):
        used = tap_any(xml, ['يلا نبدأ', 'عدّي المقدمة', 'عيش المقدمة', 'التالي'])
        if not used:
            break
        time.sleep(4)
        xml = dump('04-step-%d' % step)
        shot('04-step-%d' % step)
        note('STEP_%d=%s' % (step, used))
    if tap_text(xml, 'ارجع للساحة'):
        time.sleep(4)
        xml = dump('05-map')
    shot('05-map')
    note('MAP_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:25]))

    opened = tap_any(xml, ['تبديل الشخصية'])
    if not opened:
        tap(1000, 190, 'avatar-header')
        time.sleep(4)
        xml = dump('06-sheet')
        opened = 'avatar' if any('تبديل الشخصية' in t for t in texts(xml)) else 'no'
    time.sleep(3)
    xml = dump('06-sheet')
    shot('06-sheet')
    note('CHARACTER_SHEET=%s' % opened)
    note('SHEET_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:25]))

    for label in ['سلمى', 'يوسف', 'مريم', 'آدم', 'البنات', 'بنت']:
        if tap_text(xml, label):
            note('PICKED=%s' % label)
            break
    time.sleep(5)
    xml = dump('07-after-pick')
    shot('07-after-pick')
    note('AFTER_PICK_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:25]))

    hit = tap_any(xml, ['ساحة بلا أصوات', 'M-01', 'القضية'])
    time.sleep(6)
    xml = dump('08-case')
    shot('08-case')
    note('CASE_TAP=%s' % (hit or 'no'))
    note('CASE_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:25]))

    log = adb('logcat', '-d').stdout
    console = [l for l in log.splitlines() if 'CONSOLE' in l or 'chromium' in l.lower() and 'error' in l.lower()]
    with open(os.path.join(OUT, 'console.txt'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(console))
    crash = adb('logcat', '-d', '-b', 'crash').stdout
    with open(os.path.join(OUT, 'crash-log.txt'), 'w', encoding='utf-8') as fh:
        fh.write(crash)
    note('CONSOLE_LINES=%d' % len(console))
    for l in console[-12:]:
        note('CONSOLE: ' + l.strip()[:220])
    note('CRASH_BYTES=%d' % len(crash))

    print('\n===== SUMMARY =====', flush=True)
    for line in summary:
        print(line, flush=True)
    print('===== END =====', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
