#!/usr/bin/env python3
"""
Health Partner: Android project ko tayyar karta hai.

Workflow me `npx cap add android` ke BAAD chalta hai:
  python3 prepare.py                 -> test APK ke liye
  python3 prepare.py --release 12    -> Play Store AAB ke liye (signing + versionCode 12)

Ye teen kaam karta hai:
  1. Aapka logo (icon-only.png) har jagah lagata hai: app icon, round icon, splash screen.
  2. Asli alarm lagata hai (Android AlarmManager): awaaz baar baar bajti hai jab tak aap band na karo.
  3. Manifest me zaroori permissions aur receivers jodta hai.
"""
import os
import re
import subprocess
import sys

PKG = "com.mthakur1000.healthpartner"
RES = "android/app/src/main/res"
JAVA_DIR = "android/app/src/main/java/" + PKG.replace(".", "/")
MANIFEST = "android/app/src/main/AndroidManifest.xml"
SRC_ICON = "icon-only.png"
SRC_SOUND = "alarm.wav"
SPLASH_BG = "#0d6650"


def run(*cmd):
    subprocess.run(list(cmd), check=True)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


# ---------------------------------------------------------------- 1. LOGO
def make_icons():
    if not os.path.exists(SRC_ICON):
        sys.exit("icon-only.png nahi mila. Ye file repo ke root me honi chahiye.")
    if not os.path.isdir(RES):
        sys.exit("android/ folder nahi mila. Pehle `npx cap add android` chalao.")

    # Capacitor ke purane (default) icons hatao, taaki duplicate resource error na aaye
    for d in os.listdir(RES):
        if d.startswith("mipmap-"):
            full = os.path.join(RES, d)
            for f in os.listdir(full):
                if f.startswith("ic_launcher"):
                    os.remove(os.path.join(full, f))

    legacy = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
    adaptive = {"mdpi": 108, "hdpi": 162, "xhdpi": 216, "xxhdpi": 324, "xxxhdpi": 432}

    for dens, s in legacy.items():
        a = adaptive[dens]
        out = os.path.join(RES, "mipmap-" + dens)
        os.makedirs(out, exist_ok=True)
        half = s // 2
        # purana square icon
        run("convert", SRC_ICON, "-resize", "%dx%d" % (s, s), os.path.join(out, "ic_launcher.png"))
        # gol icon
        run("convert", SRC_ICON, "-resize", "%dx%d" % (s, s),
            "(", "-size", "%dx%d" % (s, s), "xc:none", "-fill", "white",
            "-draw", "circle %d,%d %d,0" % (half, half, half), ")",
            "-compose", "DstIn", "-composite", os.path.join(out, "ic_launcher_round.png"))
        # adaptive foreground: poora logo 60% size me, taaki hath kat na jayein.
        # Kinare halke dhundhle kiye gaye hain taaki background me ghul jayein (chauka nishan na dikhe).
        inner = a * 60 // 100
        feather = max(2, inner * 3 // 100)
        tmp_mask = os.path.join(out, "_mask.png")
        tmp_fg = os.path.join(out, "_fg.png")
        run("convert", "-size", "%dx%d" % (inner, inner), "xc:black", "-fill", "white",
            "-draw", "rectangle %d,%d %d,%d" % (feather * 2, feather * 2, inner - feather * 2 - 1, inner - feather * 2 - 1),
            "-blur", "0x%d" % feather, tmp_mask)
        run("convert", SRC_ICON, "-resize", "%dx%d" % (inner, inner), "-alpha", "off", tmp_fg)
        run("convert", tmp_fg, tmp_mask, "-compose", "CopyOpacity", "-composite", tmp_fg)
        run("convert", tmp_fg, "-background", "none", "-gravity", "center",
            "-extent", "%dx%d" % (a, a), os.path.join(out, "hp_icon_fg.png"))
        os.remove(tmp_mask)
        os.remove(tmp_fg)
        # adaptive background: wahi logo bada karke dhundhla
        run("convert", SRC_ICON, "-resize", "%dx%d" % (a, a), "-blur", "0x%d" % max(2, a // 6),
            os.path.join(out, "hp_icon_bg.png"))

    adaptive_xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@mipmap/hp_icon_bg"/>\n'
        '    <foreground android:drawable="@mipmap/hp_icon_fg"/>\n'
        '</adaptive-icon>\n'
    )
    write(os.path.join(RES, "mipmap-anydpi-v26", "ic_launcher.xml"), adaptive_xml)
    write(os.path.join(RES, "mipmap-anydpi-v26", "ic_launcher_round.xml"), adaptive_xml)

    # Splash screen: Capacitor ka default logo hatakar apna logo
    for root, _, files in os.walk(RES):
        for f in files:
            if f == "splash.png":
                p = os.path.join(root, f)
                dim = subprocess.check_output(["identify", "-format", "%w %h", p]).decode().split()
                w, h = int(dim[0]), int(dim[1])
                side = min(w, h) * 40 // 100
                run("convert", "-size", "%dx%d" % (w, h), "xc:" + SPLASH_BG,
                    "(", SRC_ICON, "-resize", "%dx%d" % (side, side), ")",
                    "-gravity", "center", "-composite", "-depth", "8", p)

    # Notification ka chhota icon (safed "+" nishan)
    write(os.path.join(RES, "drawable", "ic_stat_hp.xml"),
          '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
          '    android:width="24dp" android:height="24dp"\n'
          '    android:viewportWidth="24" android:viewportHeight="24">\n'
          '    <path android:fillColor="#FFFFFFFF"\n'
          '        android:pathData="M10,3h4v7h7v4h-7v7h-4v-7H3v-4h7z"/>\n'
          '</vector>\n')
    print("Icons, round icons aur splash ban gaye.")


# ---------------------------------------------------------------- 2. ALARM
SCHEDULER_JAVA = r'''package PKG_NAME;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.media.AudioAttributes;
import android.net.Uri;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.Calendar;

/** Asli alarm: AlarmManager.setAlarmClock(). Isko exact-alarm ki alag permission nahi chahiye. */
public class HpAlarmScheduler {
    static final String PREFS = "hp_alarms";
    static final String KEY = "list";
    static final String CH_ALARM = "hp_alarm_v2";
    static final String CH_QUIET = "hp_quiet_v2";
    static final int TEST_ID = 90909;

    static void ensureChannels(Context ctx) {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationManager nm = ctx.getSystemService(NotificationManager.class);
        if (nm.getNotificationChannel(CH_ALARM) == null) {
            Uri sound = Uri.parse("android.resource://" + ctx.getPackageName() + "/" + R.raw.alarm);
            AudioAttributes attrs = new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_ALARM)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                    .build();
            NotificationChannel ch = new NotificationChannel(CH_ALARM, "Alarm reminders", NotificationManager.IMPORTANCE_HIGH);
            ch.setDescription("Reminders that ring like an alarm");
            ch.setSound(sound, attrs);
            ch.enableVibration(true);
            ch.setVibrationPattern(new long[]{0, 800, 400, 800, 400, 800});
            ch.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
            nm.createNotificationChannel(ch);
        }
        if (nm.getNotificationChannel(CH_QUIET) == null) {
            NotificationChannel q = new NotificationChannel(CH_QUIET, "Silent reminders", NotificationManager.IMPORTANCE_DEFAULT);
            q.setDescription("Reminders without sound");
            q.setSound(null, null);
            q.enableVibration(false);
            nm.createNotificationChannel(q);
        }
    }

    private static SharedPreferences prefs(Context ctx) {
        return ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    private static PendingIntent pending(Context ctx, int id, int flags) {
        Intent i = new Intent(ctx, HpAlarmReceiver.class);
        return PendingIntent.getBroadcast(ctx, id, i, flags | PendingIntent.FLAG_IMMUTABLE);
    }

    static long nextTrigger(int hour, int minute) {
        Calendar c = Calendar.getInstance();
        c.set(Calendar.HOUR_OF_DAY, hour);
        c.set(Calendar.MINUTE, minute);
        c.set(Calendar.SECOND, 0);
        c.set(Calendar.MILLISECOND, 0);
        if (c.getTimeInMillis() <= System.currentTimeMillis() + 1000) c.add(Calendar.DAY_OF_MONTH, 1);
        return c.getTimeInMillis();
    }

    static void arm(Context ctx, int id, long whenMs, int hour, int minute,
                    String title, String body, boolean ring, boolean once) {
        AlarmManager am = ctx.getSystemService(AlarmManager.class);
        Intent i = new Intent(ctx, HpAlarmReceiver.class);
        i.putExtra("id", id);
        i.putExtra("hour", hour);
        i.putExtra("minute", minute);
        i.putExtra("title", title);
        i.putExtra("body", body);
        i.putExtra("ring", ring);
        i.putExtra("once", once);
        PendingIntent pi = PendingIntent.getBroadcast(ctx, id, i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        Intent launch = ctx.getPackageManager().getLaunchIntentForPackage(ctx.getPackageName());
        PendingIntent show = PendingIntent.getActivity(ctx, 0,
                launch != null ? launch : new Intent(),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        am.setAlarmClock(new AlarmManager.AlarmClockInfo(whenMs, show), pi);
    }

    /** Purane saare alarm hatakar nayi list lagata hai. */
    static void replaceAll(Context ctx, JSONArray items, boolean ring) throws Exception {
        cancelAll(ctx);
        JSONArray stored = new JSONArray();
        for (int n = 0; n < items.length(); n++) {
            JSONObject o = items.getJSONObject(n);
            o.put("ring", ring);
            stored.put(o);
        }
        prefs(ctx).edit().putString(KEY, stored.toString()).apply();
        armAll(ctx);
    }

    /** Phone restart ke baad bhi bulaya jata hai. */
    static void armAll(Context ctx) {
        ensureChannels(ctx);
        try {
            JSONArray list = new JSONArray(prefs(ctx).getString(KEY, "[]"));
            for (int n = 0; n < list.length(); n++) {
                JSONObject o = list.getJSONObject(n);
                int h = o.getInt("hour");
                int m = o.getInt("minute");
                arm(ctx, o.getInt("id"), nextTrigger(h, m), h, m,
                        o.optString("title", "Health Partner"), o.optString("body", ""),
                        o.optBoolean("ring", true), false);
            }
        } catch (Exception ignored) {
        }
    }

    static void cancelAll(Context ctx) {
        AlarmManager am = ctx.getSystemService(AlarmManager.class);
        try {
            JSONArray list = new JSONArray(prefs(ctx).getString(KEY, "[]"));
            for (int n = 0; n < list.length(); n++) {
                PendingIntent pi = pending(ctx, list.getJSONObject(n).getInt("id"), PendingIntent.FLAG_NO_CREATE);
                if (pi != null) {
                    am.cancel(pi);
                    pi.cancel();
                }
            }
        } catch (Exception ignored) {
        }
        prefs(ctx).edit().remove(KEY).apply();
    }
}
'''

RECEIVER_JAVA = r'''package PKG_NAME;

import android.Manifest;
import android.app.Notification;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;

import androidx.core.app.NotificationCompat;
import androidx.core.app.NotificationManagerCompat;

public class HpAlarmReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent in) {
        int id = in.getIntExtra("id", 0);
        int hour = in.getIntExtra("hour", 0);
        int minute = in.getIntExtra("minute", 0);
        String title = in.getStringExtra("title");
        String body = in.getStringExtra("body");
        boolean ring = in.getBooleanExtra("ring", true);
        boolean once = in.getBooleanExtra("once", false);
        if (title == null) title = "Health Partner";
        if (body == null) body = "";

        // setAlarmClock sirf ek baar bajta hai, isliye agle din ke liye wapas lagao
        if (!once) {
            HpAlarmScheduler.arm(ctx, id, HpAlarmScheduler.nextTrigger(hour, minute), hour, minute,
                    title, body, ring, false);
        }
        HpAlarmScheduler.ensureChannels(ctx);

        if (Build.VERSION.SDK_INT >= 33
                && ctx.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            return;
        }

        Intent launch = ctx.getPackageManager().getLaunchIntentForPackage(ctx.getPackageName());
        PendingIntent open = PendingIntent.getActivity(ctx, id,
                launch != null ? launch : new Intent(),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        NotificationCompat.Builder b = new NotificationCompat.Builder(ctx,
                ring ? HpAlarmScheduler.CH_ALARM : HpAlarmScheduler.CH_QUIET)
                .setSmallIcon(R.drawable.ic_stat_hp)
                .setContentTitle(title)
                .setContentText(body)
                .setStyle(new NotificationCompat.BigTextStyle().bigText(body))
                .setPriority(ring ? NotificationCompat.PRIORITY_MAX : NotificationCompat.PRIORITY_DEFAULT)
                .setCategory(ring ? NotificationCompat.CATEGORY_ALARM : NotificationCompat.CATEGORY_REMINDER)
                .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
                .setContentIntent(open)
                .setAutoCancel(true);
        if (ring) b.setTimeoutAfter(60000);   // 1 minute baad apne aap band

        Notification n = b.build();
        // INSISTENT: jab tak aap hatao nahi (ya 1 minute), awaaz baar baar bajti hai
        if (ring) n.flags |= Notification.FLAG_INSISTENT;

        try {
            NotificationManagerCompat.from(ctx).notify(1000 + id, n);
        } catch (SecurityException ignored) {
        }
    }
}
'''

BOOT_JAVA = r'''package PKG_NAME;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Phone restart ya app update ke baad saare alarm wapas lagata hai. */
public class HpBootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent) {
        String a = intent.getAction();
        if (Intent.ACTION_BOOT_COMPLETED.equals(a) || Intent.ACTION_MY_PACKAGE_REPLACED.equals(a)) {
            HpAlarmScheduler.armAll(ctx);
        }
    }
}
'''

PLUGIN_JAVA = r'''package PKG_NAME;

import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Context;
import android.media.AudioManager;
import android.os.Build;

import androidx.core.app.NotificationManagerCompat;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/** JavaScript me: window.Capacitor.Plugins.HpAlarm */
@CapacitorPlugin(name = "HpAlarm")
public class HpAlarmPlugin extends Plugin {

    /** Android 12+: exact alarm ki ijazat chahiye. Nahi hai to settings page khol do. */
    private boolean exactOk(PluginCall call) {
        try {
            if (Build.VERSION.SDK_INT >= 31) {
                android.app.AlarmManager am = getContext().getSystemService(android.app.AlarmManager.class);
                if (!am.canScheduleExactAlarms()) {
                    android.content.Intent i = new android.content.Intent(
                            android.provider.Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM,
                            android.net.Uri.parse("package:" + getContext().getPackageName()));
                    i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                    getContext().startActivity(i);
                    call.reject("Alarms & reminders permission needed: turn ON 'Allow setting alarms and reminders' for Health Partner, come back and test again.");
                    return false;
                }
            }
        } catch (Exception ignored) {
        }
        return true;
    }

    /** items: [{id, hour, minute, title, body}], ring: true/false */
    @PluginMethod
    public void replaceAll(PluginCall call) {
        if (!exactOk(call)) return;
        try {
            JSArray items = call.getArray("items");
            Boolean ring = call.getBoolean("ring", true);
            HpAlarmScheduler.replaceAll(getContext(), items, ring == null || ring);
            JSObject r = new JSObject();
            r.put("count", items.length());
            call.resolve(r);
        } catch (Exception e) {
            call.reject("Alarm set nahi hua: " + e.getMessage());
        }
    }

    @PluginMethod
    public void cancelAll(PluginCall call) {
        HpAlarmScheduler.cancelAll(getContext());
        call.resolve();
    }

    /** Test: kuch second baad ek baar bajta hai */
    @PluginMethod
    public void testIn(PluginCall call) {
        if (!exactOk(call)) return;
        try {
            Integer sec = call.getInt("seconds", 3);
            Boolean ring = call.getBoolean("ring", true);
            HpAlarmScheduler.ensureChannels(getContext());
            long when = System.currentTimeMillis() + (sec == null ? 3 : sec) * 1000L;
            HpAlarmScheduler.arm(getContext(), HpAlarmScheduler.TEST_ID, when, 0, 0,
                    call.getString("title", "Health Partner"),
                    call.getString("body", "Alarm test"),
                    ring == null || ring, true);
            call.resolve(diagnose());
        } catch (Exception e) {
            call.reject("Test alarm nahi laga: " + e.getMessage());
        }
    }

    /** Phone ki wo settings jinse alarm ki awaaz band ho sakti hai. */
    private JSObject diagnose() {
        JSObject r = new JSObject();
        try {
            Context c = getContext();
            NotificationManager nm = c.getSystemService(NotificationManager.class);
            r.put("notificationsEnabled", NotificationManagerCompat.from(c).areNotificationsEnabled());
            int imp = -1;
            if (Build.VERSION.SDK_INT >= 26) {
                NotificationChannel ch = nm.getNotificationChannel(HpAlarmScheduler.CH_ALARM);
                if (ch != null) imp = ch.getImportance();
            }
            r.put("channelImportance", imp);
            AudioManager am = c.getSystemService(AudioManager.class);
            r.put("alarmVolume", am.getStreamVolume(AudioManager.STREAM_ALARM));
            r.put("alarmVolumeMax", am.getStreamMaxVolume(AudioManager.STREAM_ALARM));
            r.put("dnd", nm.getCurrentInterruptionFilter());
        } catch (Exception ignored) {
        }
        return r;
    }
}
'''

MAIN_ACTIVITY_JAVA = r'''package PKG_NAME;

import android.os.Bundle;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(HpAlarmPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
'''


def make_alarm():
    if not os.path.exists(SRC_SOUND):
        sys.exit("alarm.wav nahi mila. Ye file repo ke root me honi chahiye.")
    os.makedirs(os.path.join(RES, "raw"), exist_ok=True)
    run("cp", SRC_SOUND, os.path.join(RES, "raw", "alarm.wav"))

    files = {
        "HpAlarmScheduler.java": SCHEDULER_JAVA,
        "HpAlarmReceiver.java": RECEIVER_JAVA,
        "HpBootReceiver.java": BOOT_JAVA,
        "HpAlarmPlugin.java": PLUGIN_JAVA,
        "MainActivity.java": MAIN_ACTIVITY_JAVA,
    }
    for name, src in files.items():
        write(os.path.join(JAVA_DIR, name), src.replace("PKG_NAME", PKG))
    print("Alarm code lag gaya.")


# ---------------------------------------------------------------- 3. MANIFEST
def patch_manifest():
    with open(MANIFEST, encoding="utf-8") as f:
        m = f.read()

    perms = [
        "android.permission.POST_NOTIFICATIONS",
        "android.permission.RECEIVE_BOOT_COMPLETED",
        "android.permission.SCHEDULE_EXACT_ALARM",
        "android.permission.VIBRATE",
        "android.permission.ACTIVITY_RECOGNITION",
    ]
    add = "".join('    <uses-permission android:name="%s"/>\n' % p for p in perms if p not in m)
    if "</manifest>" not in m or "</application>" not in m:
        sys.exit("AndroidManifest.xml ka format samajh nahi aaya.")
    m = m.replace("</manifest>", add + "</manifest>")

    if ".HpAlarmReceiver" not in m:
        receivers = (
            '        <receiver android:name=".HpAlarmReceiver" android:exported="false"/>\n'
            '        <receiver android:name=".HpBootReceiver" android:exported="true">\n'
            '            <intent-filter>\n'
            '                <action android:name="android.intent.action.BOOT_COMPLETED"/>\n'
            '                <action android:name="android.intent.action.MY_PACKAGE_REPLACED"/>\n'
            '            </intent-filter>\n'
            '        </receiver>\n'
        )
        m = m.replace("</application>", receivers + "    </application>")

    with open(MANIFEST, "w", encoding="utf-8") as f:
        f.write(m)
    print("Manifest theek kar diya.")


# ---------------------------------------------------------------- 4. RELEASE
SIGN_BLOCK = '''
// ---- Health Partner: Play Store release signing (prepare.py) ----
android {
    signingConfigs {
        release {
            storeFile = file(System.getenv("KEYSTORE_PATH"))
            storePassword = System.getenv("KEYSTORE_PASSWORD")
            keyAlias = System.getenv("KEY_ALIAS")
            keyPassword = System.getenv("KEY_PASSWORD")
        }
    }
    buildTypes {
        release {
            signingConfig = signingConfigs.release
        }
    }
}
'''


def patch_release(version_code):
    path = "android/app/build.gradle"
    with open(path, encoding="utf-8") as f:
        g = f.read()
    g, n = re.subn(r"versionCode\s*=?\s*\d+", "versionCode = %d" % version_code, g, count=1)
    if n != 1:
        sys.exit("build.gradle me versionCode nahi mila.")
    if "Play Store release signing" not in g:
        g += SIGN_BLOCK
    with open(path, "w", encoding="utf-8") as f:
        f.write(g)
    print("Release signing aur versionCode %d lag gaya." % version_code)


if __name__ == "__main__":
    make_icons()
    make_alarm()
    patch_manifest()
    if "--release" in sys.argv:
        patch_release(int(sys.argv[sys.argv.index("--release") + 1]))
