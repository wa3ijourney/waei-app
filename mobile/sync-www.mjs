// ينسخ web/index.html (نسخة اللعبة المنشورة) لمشروعي أندرويد وiOS. لو عدّلت اللعبة: حط الملف الجديد مكانه وشغّل: node mobile/sync-www.mjs
import fs from 'fs'; import path from 'path'; import { fileURLToPath } from 'url';
const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
let html = fs.readFileSync(path.join(root, 'web/game.html'), 'utf8');
const viewport = '<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">';
if (!/<meta name="viewport"[^>]*>/.test(html)) throw new Error('viewport meta not found');
html = html.replace(/<meta name="viewport"[^>]*>/, () => viewport);
// إضافة للتطبيق بس: زرار الرجوع يعرف نوافذ المول (ملف اللعبة الأصلي في web/ مبيتغيرش)
const appJs = fs.readFileSync(path.join(root, 'mobile/app-back.js'), 'utf8');
const end = html.lastIndexOf('</body>');
if (html.includes(appJs)) { /* الصفحة فيها زرار الرجوع أصلًا */ } else html = end < 0 ? html + `<script>${appJs}</script>` : html.slice(0, end) + `<script>${appJs}</script>` + html.slice(end);
const fonts = path.join(root, 'mobile/fonts/fonts.css');
if (fs.existsSync(fonts)) html = html.replace(/<link rel="stylesheet" href="https:\/\/fonts\.googleapis\.com[^>]*>/, () => `<style>${fs.readFileSync(fonts, 'utf8')}</style>`);
for (const dir of ['mobile/android/app/src/main/assets/www', 'mobile/ios/Waei/www']) {
  fs.mkdirSync(path.join(root, dir), { recursive: true });
  fs.writeFileSync(path.join(root, dir, 'index.html'), html);
  console.log(dir + '/index.html', Math.round(html.length / 1024), 'K chars');
}
