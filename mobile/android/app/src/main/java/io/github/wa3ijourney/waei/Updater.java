package io.github.wa3ijourney.waei;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.ProgressDialog;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * تحديث التطبيق من جوه: بيسأل GitHub عن آخر إصدار، ولو رقمه أعلى من اللي متركّب يظهر «فيه تحديث جديد».
 * لما اللاعبة تدوس «حدّث دلوقتي» بينزّل ملف التحديث ويفتح شاشة التثبيت بتاعة أندرويد (لازم تأكيدها منها).
 * التقدم المحفوظ بيفضل لأن التحديث بيتركّب فوق النسخة القديمة بنفس التوقيع.
 */
class Updater {
    private static final String API = "https://api.github.com/repos/wa3ijourney/waei-app/releases/latest";
    private static final String TAG_PREFIX = "android-build-";
    private static final long EVERY_MS = 10 * 60 * 1000L;

    private final Activity act;
    private boolean checking, dialogOpen, downloading;
    private long lastCheck;
    private File waiting; // ملف نزل ومحتاج إذن «التثبيت من التطبيق ده»

    Updater(Activity a) { act = a; }

    void onResume() {
        if (waiting != null && canInstall()) {
            File f = waiting;
            waiting = null;
            install(f);
            return;
        }
        check(false);
    }

    void check(boolean force) {
        long now = System.currentTimeMillis();
        if (checking || dialogOpen || downloading) return;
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
                .setMessage("نسخة جديدة من واعي جاهزة. تقدمك في اللعبة هيفضل زي ما هو.")
                .setPositiveButton("حدّث دلوقتي", (d, w) -> download(url, code))
                .setNegativeButton("بعدين", null)
                .setOnDismissListener(d -> dialogOpen = false)
                .show();
    }

    private void download(String url, long code) {
        downloading = true;
        ProgressDialog pd = new ProgressDialog(act);
        pd.setMessage("بنحمّل التحديث...");
        pd.setCancelable(false);
        pd.show();
        new Thread(() -> {
            File dir = new File(act.getCacheDir(), "updates");
            dir.mkdirs();
            File[] old = dir.listFiles();
            if (old != null) for (File o : old) o.delete();
            File out = new File(dir, "waei-" + code + ".apk");
            String why = "";
            boolean ok = false;
            for (int attempt = 1; attempt <= 4 && !ok; attempt++) {
                HttpURLConnection c = null;
                try {
                    long have = out.exists() ? out.length() : 0;
                    c = (HttpURLConnection) new URL(url).openConnection();
                    c.setConnectTimeout(20000);
                    c.setReadTimeout(45000);
                    c.setInstanceFollowRedirects(true);
                    c.setRequestProperty("User-Agent", "WaeiApp");
                    c.setRequestProperty("Accept-Encoding", "identity");
                    if (have > 0) c.setRequestProperty("Range", "bytes=" + have + "-");
                    int rc = c.getResponseCode();
                    if (rc != 200 && rc != 206) throw new Exception("http " + rc);
                    boolean append = rc == 206 && have > 0;
                    try (InputStream in = c.getInputStream(); OutputStream os = new FileOutputStream(out, append)) {
                        byte[] buf = new byte[65536];
                        int n;
                        while ((n = in.read(buf)) > 0) os.write(buf, 0, n);
                    }
                    if (out.length() < 1_000_000) throw new Exception("short file " + out.length());
                    ok = true;
                } catch (Exception e) {
                    why = e.getClass().getSimpleName() + (e.getMessage() == null ? "" : ": " + e.getMessage());
                    if (why.length() > 80) why = why.substring(0, 80);
                    try { Thread.sleep(1500L * attempt); } catch (InterruptedException ignored) {}
                } finally {
                    if (c != null) c.disconnect();
                }
            }
            final boolean good = ok;
            final String reason = why;
            act.runOnUiThread(() -> {
                pd.dismiss();
                downloading = false;
                if (good) { install(out); return; }
                out.delete();
                if (act.isFinishing()) return;
                new AlertDialog.Builder(act)
                        .setTitle("التحديث ماتحملش")
                        .setMessage("النت مقطّع أو بطيء. جرّبي تاني، أو نزّليه من المتصفح وركّبيه. (" + reason + ")")
                        .setPositiveButton("جرّبي تاني", (d, w) -> download(url, code))
                        .setNeutralButton("نزّليه من المتصفح", (d, w) -> {
                            try { act.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); } catch (Exception ignored) {}
                        })
                        .setNegativeButton("بعدين", null)
                        .show();
            });
        }).start();
    }

    private boolean canInstall() {
        return Build.VERSION.SDK_INT < Build.VERSION_CODES.O || act.getPackageManager().canRequestPackageInstalls();
    }

    private void install(File f) {
        if (!canInstall()) {
            waiting = f;
            Toast.makeText(act, "اسمحي للتطبيق بتركيب التحديثات، وارجعي للتطبيق", Toast.LENGTH_LONG).show();
            act.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + act.getPackageName())));
            return;
        }
        Uri u = Uri.parse("content://io.github.wa3ijourney.waei.mobile.updates/" + f.getName());
        Intent i = new Intent(Intent.ACTION_VIEW);
        i.setDataAndType(u, "application/vnd.android.package-archive");
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        try {
            act.startActivity(i);
        } catch (Exception e) {
            Toast.makeText(act, "مقدرتش أفتح شاشة التثبيت", Toast.LENGTH_LONG).show();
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
