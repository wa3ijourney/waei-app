#!/usr/bin/env python3
"""Reproduce the build 116 crash on the way to case M-01 inside the app's WebView.

Two paths, both from the neighbourhood:
  A. open case M-01 straight from the mission board,
  B. open the character switch sheet, pick a character, then "روح للمهمة"
     and open the case from the list that appears.

Every step writes a screenshot and a uiautomator dump; every WebView console
line the app logs is collected at the end.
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
CASE = 'ساحة بلا أصوات'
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
    for attempt in range(2):
        adb('shell', 'uiautomator', 'dump', '--compressed', '/sdcard/ui.xml')
        xml = adb('shell', 'cat', '/sdcard/ui.xml').stdout
        with open(os.path.join(OUT, 'ui-' + name + '.xml'), 'w', encoding='utf-8') as fh:
            fh.write(xml)
        if "isn't responding" in xml or 'Wait' in xml:
            for n in nodes(xml):
                if (n['text'] or '') == 'Wait':
                    adb('shell', 'input', 'tap', str(n['cx']), str(n['cy']), timeout=30)
                    time.sleep(3)
                    break
            else:
                break
            continue
        break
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


def console_lines():
    out = adb('logcat', '-d', timeout=90).stdout
    return [l for l in out.splitlines() if 'CONSOLE' in l]


def report_console(tag):
    lines = console_lines()
    note('CONSOLE_%s=%d' % (tag, len(lines)))
    for l in lines[-10:]:
        note('CONSOLE_%s: %s' % (tag, l.strip()[:260]))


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
    if tap_text(xml, CLOSE):
        time.sleep(3)
        xml = dump('02-closed')

    tap_any(xml, ['ادخل حي النخيل', 'ادخل على النخيل'])
    time.sleep(5)
    xml = dump('03-neighbourhood')
    for step in range(3):
        used = tap_any(xml, ['يلا نبدأ', 'عدّي المقدمة', 'عيش المقدمة', 'التالي'])
        if not used:
            break
        time.sleep(4)
        xml = dump('04-step-%d' % step)
    if tap_text(xml, 'ارجع للساحة'):
        time.sleep(4)
        xml = dump('05-map')

    # into the community zone: main menu -> حي المجتمع
    if not tap_text(xml, 'حي المجتمع'):
        tap_text(xml, 'القايمة الرئيسية')
        time.sleep(3)
        xml = dump('06-menu')
        note('MENU_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:25]))
        tap_text(xml, 'حي المجتمع')
    time.sleep(6)
    xml = dump('07-community')
    shot('07-community')
    note('COMMUNITY_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:30]))

    # A. open the case straight from the mission board
    opened = tap_any(xml, ['خريطة المهمات', 'دفتر الحي', CASE])
    time.sleep(4)
    xml = dump('08-board')
    shot('08-board')
    note('BOARD_OPENED_WITH=%s' % (opened or 'no'))
    note('BOARD_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:30]))
    hit = tap_any(xml, [CASE, 'M-01'])
    time.sleep(6)
    xml = dump('09-case-a')
    shot('09-case-a')
    note('CASE_A_TAP=%s' % (hit or 'no'))
    note('CASE_A_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:30]))
    report_console('A')

    # back out
    tap_any(xml, ['رجوع', 'اقفل', 'القايمة الرئيسية'])
    time.sleep(3)
    xml = dump('10-back')

    # B. the character switch path Ahlam used
    if not tap_text(xml, 'تبديل الشخصية'):
        tap(990, 2150, 'pa-btn-guess')
        time.sleep(4)
        xml = dump('11-sheet')
    sheet = 'تبديل الشخصية' in ' '.join(texts(xml))
    note('CHARACTER_SHEET=%s' % ('yes' if sheet else 'no'))
    shot('11-sheet')
    note('SHEET_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:25]))
    if sheet:
        tap_any(xml, ['العب بأنس', 'العب بنور'])
        time.sleep(4)
        xml = dump('12-switched')
        shot('12-switched')
        note('SWITCHED_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:20]))
        tap_any(xml, ['روح للمهمة'])
        time.sleep(5)
        xml = dump('13-cases')
        shot('13-cases')
        note('CASE_LIST_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:25]))
        hit2 = tap_any(xml, [CASE, 'M-01'])
        time.sleep(6)
        xml = dump('14-case-b')
        shot('14-case-b')
        note('CASE_B_TAP=%s' % (hit2 or 'no'))
        note('CASE_B_TEXTS=%s' % ' | '.join(sorted(set(t for t in texts(xml) if t))[:30]))
    report_console('B')

    crash = adb('logcat', '-d', '-b', 'crash').stdout
    with open(os.path.join(OUT, 'crash-log.txt'), 'w', encoding='utf-8') as fh:
        fh.write(crash)
    note('CRASH_BYTES=%d' % len(crash))

    print('\n===== SUMMARY =====', flush=True)
    for line in summary:
        print(line, flush=True)
    print('===== END =====', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
