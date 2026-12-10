#!/usr/bin/env python3
"""Emulator check for build 116: the app opens offline, the bundled how-to-play
video plays with no network, a case opens, the video popup shows only once and
nothing crashes. Every step writes a screenshot and a uiautomator dump to
/tmp/out so the run can be inspected afterwards."""
import os
import re
import subprocess
import sys
import time
import hashlib

OUT = '/tmp/out'
PKG = 'io.github.wa3ijourney.waei.mobile'
ACT = PKG + '/io.github.wa3ijourney.waei.MainActivity'
os.makedirs(OUT, exist_ok=True)


def adb(*args, **kw):
    return subprocess.run(['adb'] + list(args), capture_output=True, text=True, **kw)


def shot(name):
    path = os.path.join(OUT, name + '.png')
    with open(path, 'wb') as fh:
        subprocess.run(['adb', 'exec-out', 'screencap', '-p'], stdout=fh)
    md5 = hashlib.md5(open(path, 'rb').read()).hexdigest()
    print('SHOT %s md5=%s' % (name, md5), flush=True)
    return path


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
        if len(nums) == 4:
            cx, cy = (nums[0] + nums[2]) // 2, (nums[1] + nums[3]) // 2
        else:
            cx = cy = -1
        out.append({'text': g('text'), 'desc': g('content-desc'),
                    'cls': g('class'), 'cx': cx, 'cy': cy, 'bounds': g('bounds')})
    return out


def texts(xml):
    return [n['text'] or n['desc'] for n in nodes(xml) if (n['text'] or n['desc'])]


def tap(x, y, label=''):
    print('TAP %s at %s,%s' % (label, x, y), flush=True)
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


def main():
    summary = []

    adb('shell', 'wm', 'size')
    print('DEVICE', adb('shell', 'wm', 'size').stdout.strip(),
          adb('shell', 'wm', 'density').stdout.strip(), flush=True)
    print('INSTALL', adb('install', '-r', '/tmp/out/waei.apk').stdout.strip(), flush=True)
    print('VERSION', adb('shell', 'dumpsys', 'package', PKG).stdout.split('versionCode')[1][:20], flush=True)
    adb('logcat', '-c')
    adb('shell', 'svc', 'wifi', 'disable')
    adb('shell', 'svc', 'data', 'disable')
    adb('shell', 'settings', 'put', 'global', 'airplane_mode_on', '1')
    time.sleep(3)
    print('AIRPLANE', adb('shell', 'settings', 'get', 'global', 'airplane_mode_on').stdout.strip(), flush=True)
    print('PING', (adb('shell', 'ping', '-c', '1', '-W', '2', 'api.github.com').stdout or
                   adb('shell', 'ping', '-c', '1', '-W', '2', 'api.github.com').stderr).strip(), flush=True)

    adb('shell', 'am', 'start', '-W', '-n', ACT)
    time.sleep(18)
    shot('01-first-run')
    xml = dump('01-first-run')
    modal = any('اقفل الفيديو' in t for t in texts(xml))
    summary.append('MODAL_ON_FIRST_RUN=%s' % ('yes' if modal else 'no'))
    if not modal:
        # the full-screen cling can sit on top; dismiss it and look again
        if tap_text(xml, 'Got it'):
            time.sleep(3)
            shot('01b-after-cling')
            xml = dump('01b-after-cling')
            modal = any('اقفل الفيديو' in t for t in texts(xml))
            summary.append('MODAL_ON_FIRST_RUN_AFTER_CLING=%s' % ('yes' if modal else 'no'))

    # play the video: tap the middle of the player, then look at the controls
    tap(540, 1160, 'video-play')
    time.sleep(8)
    shot('02-playing')
    xml = dump('02-playing')
    playing_time = [t for t in texts(xml) if re.match(r'^\d+:\d\d', t)]
    summary.append('VIDEO_TIME_NODES=%s' % (playing_time or 'none'))

    # close the video
    closed = False
    if tap_text(xml, 'اقفل الفيديو'):
        time.sleep(3)
        xml = dump('03-closed')
        closed = not any('اقفل الفيديو' in t for t in texts(xml))
    if not closed:
        tap(88, 1022, 'video-close-fallback')
        time.sleep(3)
        xml = dump('03-closed')
        closed = not any('اقفل الفيديو' in t for t in texts(xml))
    shot('03-closed')
    summary.append('VIDEO_CLOSED=%s' % ('yes' if closed else 'no'))

    # into the neighbourhood
    entered = tap_any(xml, ['ادخل حي النخيل', 'ادخل على النخيل'])
    time.sleep(5)
    shot('04-neighbourhood')
    xml = dump('04-neighbourhood')
    summary.append('ENTERED_NEIGHBOURHOOD=%s' % (entered or 'no'))

    advanced = tap_any(xml, ['عيش المقدمة', 'التالي', 'يلا نبدأ', 'ابدا', 'ابدأ'])
    time.sleep(5)
    shot('05-next')
    xml = dump('05-next')
    summary.append('ADVANCED_WITH=%s' % (advanced or 'no'))

    # open a case from the map: the hood marker carries the orange "!"
    before = set(texts(xml))
    for label, x, y in [('marker-a', 130, 1448), ('marker-b', 943, 1700), ('marker-c', 540, 1500)]:
        tap(x, y, label)
        time.sleep(5)
        xml = dump('06-case-' + label)
        now = set(texts(xml))
        if now - before:
            summary.append('CASE_OPENED_WITH=%s new_text=%d' % (label, len(now - before)))
            break
    else:
        summary.append('CASE_OPENED_WITH=no')
    shot('06-case')
    summary.append('CASE_TEXTS=%s' % ' | '.join(sorted(t for t in texts(xml) if t)[:12]))

    tap(540, 2050, 'case-next')
    time.sleep(4)
    shot('07-case-next')
    dump('07-case-next')

    # second launch: the video popup must not come back
    adb('shell', 'am', 'force-stop', PKG)
    time.sleep(2)
    adb('shell', 'am', 'start', '-W', '-n', ACT)
    time.sleep(16)
    shot('08-second-launch')
    xml = dump('08-second-launch')
    again = any('اقفل الفيديو' in t for t in texts(xml))
    summary.append('MODAL_ON_SECOND_LAUNCH=%s' % ('yes' if again else 'no'))

    # a decoder for the bundled file means the WebView really played it offline
    pid = ''
    for line in adb('shell', 'pidof', PKG).stdout.split():
        pid = line.strip()
    logcat = adb('logcat', '-d').stdout
    decoder = [l for l in logcat.splitlines() if 'MediaCodec video decoder' in l and (not pid or ' %s ' % pid in l)]
    summary.append('VIDEO_DECODER_LINES=%d' % len(decoder))
    for l in decoder[:3]:
        summary.append('DECODER: ' + l.strip()[:160])

    crash = adb('logcat', '-d', '-b', 'crash').stdout
    with open(os.path.join(OUT, 'crash-log.txt'), 'w', encoding='utf-8') as fh:
        fh.write(crash)
    summary.append('CRASH_LOG_BYTES=%d' % len(crash))
    summary.append('FATAL_EXCEPTION=%s' % ('yes' if 'FATAL EXCEPTION' in crash else 'no'))

    print('\n===== SUMMARY =====')
    for line in summary:
        print(line)
    print('===== END =====')
    return 1 if 'FATAL EXCEPTION=yes' in summary else 0


if __name__ == '__main__':
    sys.exit(main())
