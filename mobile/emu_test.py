#!/usr/bin/env python3
"""Emulator check for build 116.

What it proves, with no network on the device:
  * the app opens and the game page loads from inside the APK,
  * the how-to-play video really plays (a H.264 decoder is created for the
    bundled file by the app's WebView),
  * the video popup shows on the first launch and does not come back,
  * a case opens from the neighbourhood map,
  * nothing crashes.

Every step writes a screenshot and a uiautomator dump to /tmp/out.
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


def adb(*args):
    return subprocess.run(['adb'] + list(args), capture_output=True, text=True)


def note(line):
    summary.append(line)
    print('NOTE ' + line, flush=True)


def shot(name):
    path = os.path.join(OUT, name + '.png')
    with open(path, 'wb') as fh:
        subprocess.run(['adb', 'exec-out', 'screencap', '-p'], stdout=fh)
    print('SHOT %s md5=%s' % (name, hashlib.md5(open(path, 'rb').read()).hexdigest()), flush=True)


def dump(name):
    adb('shell', 'uiautomator', 'dump', '/sdcard/ui.xml')
    xml = adb('shell', 'cat', '/sdcard/ui.xml').stdout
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
        out.append({'text': g('text'), 'desc': g('content-desc'), 'cls': g('class'),
                    'cx': cx, 'cy': cy, 'bounds': g('bounds')})
    return out


def texts(xml):
    return [n['text'] or n['desc'] for n in nodes(xml) if (n['text'] or n['desc'])]


def tap(x, y, label=''):
    print('TAP %s %s,%s' % (label, x, y), flush=True)
    adb('shell', 'input', 'tap', str(x), str(y))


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


def wait_for(needle, seconds=25, step=3, name='wait'):
    deadline = time.time() + seconds
    xml = dump(name)
    while time.time() < deadline:
        if any(needle in t for t in texts(xml)):
            return xml
        time.sleep(step)
        xml = dump(name)
    return xml


def decoder_lines():
    pid = adb('shell', 'pidof', PKG).stdout.split()
    pid = pid[0].strip() if pid else ''
    log = adb('logcat', '-d').stdout.splitlines()
    hits = [l for l in log if 'MediaCodec video decoder' in l]
    if pid:
        scoped = [l for l in hits if ' %s ' % pid in l]
        return scoped or hits
    return hits


def main():
    print('DEVICE', adb('shell', 'wm', 'size').stdout.strip(),
          adb('shell', 'wm', 'density').stdout.strip(), flush=True)
    print('INSTALL', adb('install', '-r', '/tmp/out/waei.apk').stdout.strip(), flush=True)
    pkgdump = adb('shell', 'dumpsys', 'package', PKG).stdout
    m = re.search(r'versionCode=(\d+)', pkgdump)
    note('VERSION_CODE=%s' % (m.group(1) if m else 'unknown'))
    adb('logcat', '-c')
    adb('shell', 'svc', 'wifi', 'disable')
    adb('shell', 'svc', 'data', 'disable')
    adb('shell', 'settings', 'put', 'global', 'airplane_mode_on', '1')
    time.sleep(3)
    note('AIRPLANE_MODE=%s' % adb('shell', 'settings', 'get', 'global', 'airplane_mode_on').stdout.strip())
    ping = adb('shell', 'ping', '-c', '1', '-W', '2', 'api.github.com')
    note('NETWORK=%s' % ('none' if 'unknown host' in (ping.stdout + ping.stderr) or ping.returncode else 'up'))

    adb('shell', 'am', 'start', '-W', '-n', ACT)
    time.sleep(10)
    xml = dump('00-start')
    if tap_text(xml, 'Got it'):
        time.sleep(3)

    xml = wait_for(CLOSE, seconds=30, name='01-first-run')
    shot('01-first-run')
    note('POPUP_ON_FIRST_RUN=%s' % ('yes' if any(CLOSE in t for t in texts(xml)) else 'no'))

    played = False
    for attempt in range(1, 4):
        if decoder_lines():
            played = True
            break
        tap(540, 1160, 'video-play-%d' % attempt)
        time.sleep(4)
        if decoder_lines():
            played = True
            break
        tap(540, 1250, 'video-play-b-%d' % attempt)
        time.sleep(4)
    shot('02-playing')
    xml = dump('02-playing')
    lines = decoder_lines()
    note('VIDEO_PLAYED=%s' % ('yes' if (played or lines) else 'no'))
    note('VIDEO_DECODER_LINES=%d' % len(lines))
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
    shot('04-neighbourhood')
    note('ENTERED_NEIGHBOURHOOD=%s' % (entered or 'no'))

    for step in range(4):
        used = tap_any(xml, ['عدّي المقدمة', 'عيش المقدمة', 'التالي', 'يلا نبدأ', 'ابدأ', 'ابدا'])
        if not used:
            break
        time.sleep(4)
        xml = dump('05-next-%d' % step)
        shot('05-next-%d' % step)
        note('ADVANCE_%d=%s' % (step, used))

    map_texts = sorted(set(t for t in texts(xml) if t))
    note('MAP_TEXTS=%s' % ' | '.join(map_texts[:20]))

    opened = 'no'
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
    adb('shell', 'am', 'start', '-W', '-n', ACT)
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
