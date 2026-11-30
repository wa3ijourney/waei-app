// يرسم أيقونة التطبيق وشعار شاشة البداية (رسم أصلي بالكود) ثم ينسخها بالمقاسات المطلوبة لأندرويد وiOS
const { chromium } = require('playwright'); const fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..');
const sky = () => {
  const b = [[150,150],[256,230],[362,180],[468,300],[580,210],[692,260],[798,170]];
  return b.map(([x, h], i) => { const w = 96, y = 820 - h; let s = `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${i % 2 ? 40 : 8}" fill="${i % 2 ? '#2b4383' : '#34509a'}"/>`;
    for (let r = y + 40; r < 790; r += 52) for (let c = 0; c < 2; c++) if ((i + c + r) % 3) s += `<rect x="${x + 20 + c * 36}" y="${r}" width="20" height="26" rx="4" fill="#f4c35a"/>`; return s; }).join('');
};
const word = (y, size) => `<text x="512" y="${y}" text-anchor="middle" direction="rtl" font-family="DejaVu Sans" font-weight="bold" font-size="${size}" fill="#fff6dd">واعي</text>`;
const art = (mode) => {
  const bg = mode === 'fg' || mode === 'logo' ? '' : `<rect width="1024" height="1024" fill="url(#g)"/>`;
  const inner = `<circle cx="512" cy="390" r="250" fill="#f4c35a" opacity=".13"/>${sky()}<rect x="130" y="818" width="784" height="16" rx="8" fill="#f4c35a"/>${word(470, 250)}`;
  const scale = mode === 'fg' ? `<g transform="translate(512 512) scale(.66) translate(-522 -500)">${inner}</g>` : `<g transform="translate(-10 0)">${inner}</g>`;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="100%" height="100%"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1d3265"/><stop offset="1" stop-color="#0c1530"/></linearGradient></defs>${bg}${scale}</svg>`;
};
(async () => {
  const br = await chromium.launch(); const p = await br.newPage();
  const shot = async (mode, size, out, round) => {
    await p.setViewportSize({ width: size, height: size });
    await p.setContent(`<body style="margin:0;background:transparent"><div style="width:${size}px;height:${size}px;${round ? 'border-radius:50%;' : ''}overflow:hidden">${art(mode)}</div></body>`);
    fs.mkdirSync(path.dirname(out), { recursive: true }); await p.screenshot({ path: out, omitBackground: mode !== 'icon' || !!round });
  };
  const res = path.join(root, 'android/app/src/main/res');
  for (const [d, k] of [['mdpi', 1], ['hdpi', 1.5], ['xhdpi', 2], ['xxhdpi', 3], ['xxxhdpi', 4]]) {
    await shot('icon', 48 * k, `${res}/mipmap-${d}/ic_launcher.png`);
    await shot('icon', 48 * k, `${res}/mipmap-${d}/ic_launcher_round.png`, true);
    await shot('fg', 108 * k, `${res}/mipmap-${d}/ic_launcher_foreground.png`);
  }
  await shot('fg', 1152, `${res}/drawable-nodpi/splash_logo.png`);
  const x = path.join(root, 'ios/Waei/Assets.xcassets');
  await shot('icon', 1024, `${x}/AppIcon.appiconset/AppIcon-1024.png`);
  await shot('fg', 600, `${x}/LaunchLogo.imageset/LaunchLogo.png`);
  await shot('icon', 1024, path.join(__dirname, 'icon-1024.png'));
  await br.close(); console.log('icons ok');
})();
