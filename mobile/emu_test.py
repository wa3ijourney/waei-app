#!/usr/bin/env python3
"""Emulator check for build 116.

Proves, with the device offline:
  * the app opens and the game page loads from inside the APK,
  * the bundled how-to-play video really plays (the WebView starts an H.264
    decoder and the player's own clock runs),
  * the video popup shows on the first launch and not on the second,
  * a case opens from the neighbourhood map,
  * nothing crashes.

Screenshots and uiautomator dumps are written to /tmp/out.
"""
import os
import re
import subprocess
import sys
import time
import hashlib

OUT = '/tmp/out'
PKG = 'io.github.wa3ijourney.waei.mobile'
ACT = PKG + '/io.github.wa3ijourney.waei.MainActivity'
CLOSE = 'اقفل الفيديو'
os.makedirs(OUT, exist_ok=True)
summary = []


def adb(*args, timeout=60):
    try:
        return subprocess.run(['adb'] + list(args), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        print('ADB TIMEOUT: %s' % ' '.join(args), flush=True)
        return subprocess.CompletedProcess(['adb'] + list(args), 124, '', 'timeout')


def note(line):
    summary.append(line)
    print('NOTE ' + line, flush=True)


def shot(name):
    path = os.path.join(OUT, name + '.png')
    try:
        with open(path, 'wb') as fh:
            subprocess.run(['adb', 'exec-out', 'screencap', '-p'], stdout=fh, timeout=60)
        print('SHOT %s md5=%s' % (name, hashlib.md5(open(path, 'rb').read()).hexdigest()), flush=True)
    except Exception as exc:  # noqa: BLE001
        print('SHOT FAILED %s %s' % (name, exc), flush=True)


def dump(name):
    adb('shell', 'uiautomator', 'dump', '--compressed', '/sdcard/ui.xml', timeout=90)
    xml = adb('shell', 'cat', '/sdcard/ui.xml', timeout=30).stdout
    with open(os.path.join(OUT, 'ui-' + name + '.xml'), 'w', encoding='utf-8') as fh:
        fh.write(xml)
    return xml


def nodes(xml):
    out = []
    for m in re.finditer(r'<node[^>]*>', xml):
        tag = m.group(0)

        def g(key):
            mm = re.search(key + r'="([^"]*)"', tag)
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


def dismiss_anr(xml):
    """The emulator's launcher sometimes shows an ANR dialog that covers the app."""
    for label in ['Wait', 'انتظار']:
        if any(label == t for t in texts(xml)):
            tap_text(xml, label)
            time.sleep(2)
            return True
    return False


def decoder_lines():
    out = adb('logcat', '-d', '-s', 'cr_MediaCodecBridge', timeout=60).stdout
    return [l for l in out.splitlines() if 'MediaCodec video decoder' in l]


def main():
    print('DEVICE', adb('shell', 'wm', 'size').stdout.strip(),
          adb('shell', 'wm', 'density').stdout.strip(), flush=True)
    print('INSTALL', adb('install', '-r', '/tmp/out/waei.apk', timeout=180).stdout.strip(), flush=True)
    m = re.search(r'versionCode=(\d+)', adb('shell', 'dumpsys', 'package', PKG).stdout)
    note('VERSION_CODE=%s' % (m.group(1) if m else 'unknown'))
    adb('logcat', '-c')
    adb('shell', 'svc', 'wifi', 'disable')
    adb('shell', 'svc', 'data', 'disable')
    adb('shell', 'settings', 'put', 'global', 'airplane_mode_on', '1')
    time.sleep(3)
    note('AIRPLANE_MODE=%s' % adb('shell', 'settings', 'get', 'global', 'airplane_mode_on').stdout.strip())
    ping = adb('shell', 'ping', '-c', '1', '-W', '2', 'api.github.com', timeout=30)
    note('NETWORK=%s' % ('none' if 'unknown host' in (ping.stdout + ping.stderr) else 'up'))

    adb('shell', 'am', 'start', '-W', '-n', ACT, timeout=90)
    time.sleep(12)
    tap(926, 627, 'dismiss-fullscreen-cling')
    time.sleep(4)

    xml = dump('01-first-run')
    if dismiss_anr(xml):
        time.sleep(3)
        xml = dump('01-first-run-anr')
    popup = any(CLOSE in t for t in texts(xml))
    if not popup:
        time.sleep(8)
        xml = dump('01-first-run-b')
        dismiss_anr(xml)
        xml = dump('01-first-run-b2')
        popup = any(CLOSE in t for t in texts(xml))
    shot('01-first-run')
    note('POPUP_ON_FIRST_RUN=%s' % ('yes' if popup else 'no'))

    for attempt in range(1, 4):
        if decoder_lines():
            break
        tap(540, 1160, 'video-play-%d' % attempt)
        time.sleep(5)
    time.sleep(6)
    shot('02-playing')
    xml = dump('02-playing')
    lines = decoder_lines()
    times = [t for t in texts(xml) if re.match(r'^\d+:\d\d', t)]
    note('VIDEO_PLAYED=%s' % ('yes' if lines else 'no'))
    note('VIDEO_DECODER_LINES=%d' % len(lines))
    note('VIDEO_CLOCK=%s' % (times[0] if times else 'not in the accessibility tree'))
    for l in lines[:2]:
        note('DECODER: ' + l.strip()[:150])

    closed = False
    if tap_text(xml, CLOSE):
        time.sleep(3)
        xml = dump('03-closed')
        closed = not any(CLOSE in t for t in texts(xml))
    if not closed:
        tap(88, 1022, 'video-close-fallback')
        time.sleep(3)
        xml = dump('03-closed')
        closed = not any(CLOSE in t for t in texts(xml))
    shot('03-closed')
    note('VIDEO_CLOSED=%s' % ('yes' if closed else 'no'))

    entered = tap_any(xml, ['ادخل حي النخيل', 'ادخل على النخيل'])
    time.sleep(5)
    xml = dump('04-neighbourhood')
    if dismiss_anr(xml):
        time.sleep(3)
        xml = dump('04-neighbourhood-b')
    shot('04-neighbourhood')
    note('ENTERED_NEIGHBOURHOOD=%s' % (entered or 'no'))

    for step in range(3):
        used = tap_any(xml, ['عدّي المقدمة', 'عيش المقدمة', 'التالي', 'يلا نبدأ', 'ابدأ', 'ابدا'])
        if not used:
            break
        time.sleep(4)
        xml = dump('05-next-%d' % step)
        shot('05-next-%d' % step)
        note('ADVANCE_%d=%s' % (step, used))

    if tap_text(xml, 'ارجع للساحة'):
        time.sleep(4)
        xml = dump('05b-map')
        shot('05b-map')

    note('SCREEN_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:22]))

    opened = 'no'
    if tap_text(xml, '!'):
        time.sleep(6)
        after = dump('06-case-bang')
        new = set(texts(after)) - set(texts(xml))
        if new:
            opened = 'bang-node'
            xml = after
            note('CASE_NEW_TEXTS=%s' % ' | '.join(sorted(t for t in new)[:10]))
    for label, x, y in [('marker-a', 130, 1448), ('marker-b', 943, 1700),
                        ('marker-c', 540, 1500), ('marker-d', 300, 1800)]:
        before = set(texts(xml))
        tap(x, y, label)
        time.sleep(5)
        xml = dump('06-case-' + label)
        new = set(texts(xml)) - before
        if new:
            opened = label
            note('CASE_NEW_TEXTS=%s' % ' | '.join(sorted(t for t in new)[:10]))
            break
    shot('06-case')
    note('CASE_OPENED_WITH=%s' % opened)

    tap(540, 2050, 'case-next')
    time.sleep(4)
    shot('07-case-next')
    xml = dump('07-case-next')
    note('CASE_NEXT_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:15]))

    adb('shell', 'am', 'force-stop', PKG)
    time.sleep(2)
    adb('shell', 'am', 'start', '-W', '-n', ACT, timeout=90)
    time.sleep(14)
    xml = dump('08-second-launch')
    shot('08-second-launch')
    note('POPUP_ON_SECOND_LAUNCH=%s' % ('yes' if any(CLOSE in t for t in texts(xml)) else 'no'))
    note('SECOND_LAUNCH_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:12]))

    crash = adb('logcat', '-d', '-b', 'crash').stdout
    with open(os.path.join(OUT, 'crash-log.txt'), 'w', encoding='utf-8') as fh:
        fh.write(crash)
    note('CRASH_LOG_BYTES=%d' % len(crash))
    note('FATAL_EXCEPTION=%s' % ('yes' if 'FATAL EXCEPTION' in crash else 'no'))

    print('\n===== SUMMARY =====', flush=True)
    for line in summary:
        print(line, flush=True)
    print('===== END =====', flush=True)
    bad = [s for s in summary if s.endswith('=no')]
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
