package io.github.wa3ijourney.waei;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.os.Build;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * التحديث من غير ما التطبيق ينزّل ويثبّت ملفات بنفسه:
 * بيسأل GitHub عن آخر إصدار، ولو رقمه أعلى من اللي متركّب يظهر «فيه تحديث جديد»،
 * ولما اللاعبة تدوس «حدّث دلوقتي» بنفتح صفحة تحميل النسخة الجديدة في متصفح الموبايل،
 * وهي تنزّل الملف وتدوس تثبيت من هناك. التقدم المحفوظ بيفضل لأن النسخة الجديدة بتتركّب فوق القديمة بنفس التوقيع.
 */
class Updater {
    private static final String API = "https://api.github.com/repos/wa3ijourney/waei-app/releases/latest";
    private static final String TAG_PREFIX = "android-build-";
    private static final long EVERY_MS = 10 * 60 * 1000L;

    private final Activity act;
    private boolean checking, dialogOpen;
    private long lastCheck;

    Updater(Activity a) { act = a; }

    void onResume() { check(false); }

    void check(boolean force) {
        long now = System.currentTimeMillis();
        if (checking || dialogOpen) return;
        if (!force && now - lastCheck < EVERY_MS) return;
        lastCheck = now;
        checking = true;
        new Thread(() -> {
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(API).openConnection();
                c.setConnectTimeout(8000);
                c.setReadTimeout(8000);
                c.setRequestProperty("Accept", "application/vnd.github+json");
                c.setRequestProperty("User-Agent", "WaeiApp");
                if (c.getResponseCode() != 200) return;
                String body = readAll(c.getInputStream());
                JSONObject rel = new JSONObject(body);
                String tag = rel.optString("tag_name", "");
                if (!tag.startsWith(TAG_PREFIX)) return;
                long remote = Long.parseLong(tag.substring(TAG_PREFIX.length()).trim());
                if (remote <= installedCode()) return;
                String url = null;
                JSONArray assets = rel.optJSONArray("assets");
                if (assets != null) {
                    for (int i = 0; i < assets.length(); i++) {
                        JSONObject a = assets.getJSONObject(i);
                        if (a.optString("name", "").endsWith(".apk")) { url = a.optString("browser_download_url"); break; }
                    }
                }
                if (url == null || !url.startsWith("https://")) return;
                final String fin = url;
                final long code = remote;
                act.runOnUiThread(() -> ask(fin, code));
            } catch (Exception ignored) {
                // مفيش نت أو GitHub مش بيرد: اللعبة تفتح عادي من غير رسالة
            } finally {
                checking = false;
            }
        }).start();
    }

    private long installedCode() throws Exception {
        PackageInfo p = act.getPackageManager().getPackageInfo(act.getPackageName(), 0);
        return Build.VERSION.SDK_INT >= Build.VERSION_CODES.P ? p.getLongVersionCode() : p.versionCode;
    }

    private void ask(String url, long code) {
        if (act.isFinishing() || dialogOpen) return;
        dialogOpen = true;
        new AlertDialog.Builder(act)
                .setTitle("فيه تحديث جديد")
                .setMessage("نسخة جديدة من واعي جاهزة. هتفتح لك صفحة التحميل في المتصفح، نزّليها ودوسي تثبيت. تقدمك في اللعبة هيفضل زي ما هو.")
                .setPositiveButton("حدّث دلوقتي", (d, w) -> openInBrowser(url))
                .setNegativeButton("بعدين", null)
                .setOnDismissListener(d -> dialogOpen = false)
                .show();
    }

    private void openInBrowser(String url) {
        try {
            Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            act.startActivity(i);
        } catch (Exception e) {
            Toast.makeText(act, "افتحي اللينك ده في المتصفح: " + url, Toast.LENGTH_LONG).show();
        }
    }

    private static String readAll(InputStream in) throws Exception {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) b.write(buf, 0, n);
        in.close();
        return b.toString("UTF-8");
    }
}
