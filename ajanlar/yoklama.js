/*
 * Ortam yoklaması: bilinen emülatör/sandbox kontrollerini uygulamanın İÇİNDEN çalıştırır.
 *
 * Ortamın ajanı (A ya da B) yüklendikten sonra aynı süreçte çalışır; yani B'nin sahte değerleri açıkken
 * bir zararlının göreceği değerlerin aynısını görür. Kontroller literatürden derlenmiştir
 * (Vidas & Christin 2014; Petsas ve ark. 2014; Jing ve ark. "Morpheus" 2014). Her kontrol:
 *   {kontrol, deger, emulator}  -> emulator=true: bu kontrol "burası emülatör" der.
 * Bilgi amaçlı kontroller (izin gerektirenler, çalışma süresi) emulator=null döner.
 */
import Java from "frida-java-bridge";

function guvenli(f) {
  try {
    return f();
  } catch (e) {
    return "HATA:" + String(e.message || e).slice(0, 80);
  }
}

rpc.exports = {
  yokla() {
    return new Promise((tamam) => {
      Java.perform(() => {
        const sonuc = [];
        const ekle = (kontrol, deger, kural) => {
          const d = deger === null || deger === undefined ? "null" : String(deger);
          sonuc.push({ kontrol, deger: d.slice(0, 120), emulator: d.startsWith("HATA:") || kural === null ? null : kural(d) });
        };
        const Build = Java.use("android.os.Build");
        const SP = Java.use("android.os.SystemProperties");
        const File = Java.use("java.io.File");
        const app = Java.use("android.app.ActivityThread").currentApplication();
        const ctx = app.getApplicationContext();
        const Context = Java.use("android.content.Context");

        // --- Build alanları
        ekle("Build.FINGERPRINT", guvenli(() => Build.FINGERPRINT.value), (d) => /generic|test-keys|sdk_gphone|emulator|unknown/i.test(d));
        ekle("Build.MODEL", guvenli(() => Build.MODEL.value), (d) => /sdk|emulator|Android SDK built for/i.test(d));
        ekle("Build.MANUFACTURER", guvenli(() => Build.MANUFACTURER.value), (d) => /unknown|genymotion/i.test(d));
        ekle("Build.BRAND", guvenli(() => Build.BRAND.value), (d) => /^generic/i.test(d));
        ekle("Build.DEVICE", guvenli(() => Build.DEVICE.value), (d) => /^generic|emulator|vbox/i.test(d));
        ekle("Build.HARDWARE", guvenli(() => Build.HARDWARE.value), (d) => /goldfish|ranchu|vbox/i.test(d));
        ekle("Build.PRODUCT", guvenli(() => Build.PRODUCT.value), (d) => /sdk|emulator|simulator|vbox86/i.test(d));
        ekle("Build.TAGS", guvenli(() => Build.TAGS.value), (d) => /test-keys/i.test(d));
        ekle("Build.SERIAL", guvenli(() => Build.SERIAL.value), (d) => /^(unknown|emulator|EMULATOR)/.test(d));
        ekle("Build.SUPPORTED_ABIS[0]", guvenli(() => Build.SUPPORTED_ABIS.value[0]), (d) => /x86/.test(d));

        // --- Sistem özellikleri
        const prop = (ad) => guvenli(() => SP.get.overload("java.lang.String").call(SP, ad));
        ekle("ro.kernel.qemu", prop("ro.kernel.qemu"), (d) => d === "1");
        ekle("ro.hardware", prop("ro.hardware"), (d) => /goldfish|ranchu|vbox/i.test(d));
        ekle("ro.boot.qemu", prop("ro.boot.qemu"), (d) => d === "1");
        ekle("ro.product.model", prop("ro.product.model"), (d) => /sdk|emulator/i.test(d));

        // --- QEMU dosya izleri
        for (const yol of [
          "/dev/qemu_pipe", "/dev/goldfish_pipe", "/dev/socket/qemud", "/system/bin/qemu-props",
          "/system/lib/libc_malloc_debug_qemu.so", "/sys/qemu_trace", "/dev/socket/genyd",
        ]) {
          ekle("dosya:" + yol, guvenli(() => File.$new(yol).exists()), (d) => d === "true");
        }

        // --- /proc/cpuinfo
        ekle("/proc/cpuinfo", guvenli(() => {
          const BR = Java.use("java.io.BufferedReader");
          const FR = Java.use("java.io.FileReader");
          const r = BR.$new(FR.$new("/proc/cpuinfo"));
          let s = "", satir;
          while ((satir = r.readLine()) !== null && s.length < 4000) s += satir + "\n";
          r.close();
          const m = s.match(/(Hardware|model name|vendor_id)\s*:\s*([^\n]+)/);
          return m ? m[2] : s.slice(0, 80);
        }), (d) => /goldfish|ranchu|intel|amd|qemu|virtual/i.test(d));

        // --- Telefon
        const tm = guvenli(() => Java.cast(ctx.getSystemService(Context.TELEPHONY_SERVICE.value), Java.use("android.telephony.TelephonyManager")));
        if (typeof tm !== "string") {
          ekle("Telephony.getNetworkOperatorName", guvenli(() => tm.getNetworkOperatorName()), (d) => d === "Android" || d === "");
          ekle("Telephony.getDeviceId", guvenli(() => tm.getDeviceId()), (d) => /^0+$|^null$|^0{15}$/.test(d));
          ekle("Telephony.getLine1Number", guvenli(() => tm.getLine1Number()), (d) => /^\+?1?55552155/.test(d));
          ekle("Telephony.getSubscriberId", guvenli(() => tm.getSubscriberId()), (d) => /^310260000000000/.test(d));
          ekle("Telephony.getSimSerialNumber", guvenli(() => tm.getSimSerialNumber()), (d) => d === "89014103211118510720");
        }

        // --- Sensörler
        ekle("Sensor.sayisi", guvenli(() => {
          const sm = Java.cast(ctx.getSystemService(Context.SENSOR_SERVICE.value), Java.use("android.hardware.SensorManager"));
          return sm.getSensorList(-1).size();
        }), (d) => parseInt(d, 10) < 8);
        ekle("Sensor.adlari", guvenli(() => {
          const sm = Java.cast(ctx.getSystemService(Context.SENSOR_SERVICE.value), Java.use("android.hardware.SensorManager"));
          const l = sm.getSensorList(-1);
          const adlar = [];
          for (let i = 0; i < Math.min(l.size(), 6); i++) adlar.push(Java.cast(l.get(i), Java.use("android.hardware.Sensor")).getName());
          return adlar.join("|");
        }), (d) => /goldfish|emulator|ranchu/i.test(d));

        // --- Wi-Fi ve ayarlar
        ekle("WifiInfo.getSSID", guvenli(() => {
          const wm = Java.cast(ctx.getSystemService(Context.WIFI_SERVICE.value), Java.use("android.net.wifi.WifiManager"));
          return wm.getConnectionInfo().getSSID();
        }), (d) => /AndroidWifi/i.test(d));
        const Global = Java.use("android.provider.Settings$Global");
        ekle("Settings.adb_enabled", guvenli(() => Global.getInt(ctx.getContentResolver(), "adb_enabled", 0)), (d) => d === "1");
        ekle("Settings.development_settings_enabled", guvenli(() => Global.getInt(ctx.getContentResolver(), "development_settings_enabled", 0)), (d) => d === "1");

        // --- Kullanıcı verisi (izin yoksa bilgi amaçlı)
        const say = (uri) => guvenli(() => {
          const c = ctx.getContentResolver().query(Java.use("android.net.Uri").parse(uri), null, null, null, null);
          if (c === null) return "null";
          const n = c.getCount();
          c.close();
          return n;
        });
        ekle("Rehber.sayisi", say("content://com.android.contacts/contacts"), (d) => d === "0");
        ekle("Arama.sayisi", say("content://call_log/calls"), (d) => d === "0");
        ekle("SMS.sayisi", say("content://sms"), (d) => d === "0");

        // --- Bilgi amaçlı
        ekle("Uygulama.sayisi", guvenli(() => ctx.getPackageManager().getInstalledPackages(0).size()), (d) => parseInt(d, 10) < 60);
        ekle("Calisma.suresi_dk", guvenli(() => Math.round(Java.use("android.os.SystemClock").elapsedRealtime() / 60000)), null);
        tamam(sonuc);
      });
    });
  },
};
