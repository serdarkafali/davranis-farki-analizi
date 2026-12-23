/*
 * DFA Frida ajanı - her iki ortamda da AYNI izleme yapılır (hocanın 1. ve 3. maddesi).
 * Ortam B'de ek olarak "gerçek telefon" sahteleme açılır (sahte: true).
 *
 * Neden tek ajan? İzleme ve sahteleme aynı metotlara (ör. getDeviceId) kanca atıyor.
 * İki ayrı script olsaydı biri diğerinin kancasını ezerdi. Tek ajan: önce kaydet, sonra
 * (B ise) sahte değeri döndür.
 *
 * Mesaj biçimi (toplu, 500 ms'de bir gönderilir):
 *   {t:"olay", olaylar:[{k:"api"|"ag"|"kontrol", a:"<ad>", d:"<detay>", z:<epoch ms>}, ...]}
 *   k=api     -> hassas API çağrısı (SMS, kimlik, konum, dinamik kod...)
 *   k=ag      -> uygulamanın kendi ağ etkinliği (DNS, connect, URL, gönderilen bayt)
 *   k=kontrol -> ortam kontrolü girişimi (qemu dosyası, ro.kernel.qemu, frida portu...)
 */
import Java from "frida-java-bridge";

const tampon = [];
function kaydet(k, a, d) {
  tampon.push({ k, a, d: d === undefined ? "" : String(d).slice(0, 200), z: Date.now() });
  if (tampon.length >= 400) bosalt();
}
function bosalt() {
  if (tampon.length) send({ t: "olay", olaylar: tampon.splice(0, tampon.length) });
}
setInterval(bosalt, 500);

// ---------------- Ortam B sahte değerleri (gerçek bir Samsung Galaxy S21 gibi) -------------
const SAHTE_BUILD = {
  MODEL: "SM-G991B", MANUFACTURER: "samsung", BRAND: "samsung", DEVICE: "o1s",
  PRODUCT: "o1sxeea", HARDWARE: "exynos2100", BOARD: "exynos2100", HOST: "21DJB3A2",
  TAGS: "release-keys", TYPE: "user", BOOTLOADER: "G991BXXU3AUE1",
  FINGERPRINT: "samsung/o1sxeea/o1s:11/RP1A.200720.012/G991BXXU3AUE1:user/release-keys",
};
// Katman "kimlik": ek Build alanları
const SAHTE_ABI = {
  SUPPORTED_ABIS: ["arm64-v8a", "armeabi-v7a", "armeabi"], SUPPORTED_64_BIT_ABIS: ["arm64-v8a"],
  SUPPORTED_32_BIT_ABIS: ["armeabi-v7a", "armeabi"], CPU_ABI: "arm64-v8a", CPU_ABI2: "",
};
const SAHTE_BUILD_EK = { SERIAL: "R5CR30ABCDE", ID: "RP1A.200720.012", DISPLAY: "RP1A.200720.012.G991BXXU3AUE1", RADIO: "G991BXXU3AUE1" };
const SAHTE_PROP = {
  "ro.kernel.qemu": "", "ro.boot.qemu": "", "ro.kernel.android.qemud": "", "init.svc.qemud": "",
  "init.svc.qemu-props": "", "qemu.hw.mainkeys": "", "qemu.sf.lcd_density": "", "ro.boot.hardware": "exynos2100",
  "ro.hardware": "exynos2100", "ro.product.model": SAHTE_BUILD.MODEL, "ro.product.brand": "samsung",
  "ro.product.manufacturer": "samsung", "ro.product.device": "o1s", "ro.product.name": "o1sxeea",
  "ro.build.fingerprint": SAHTE_BUILD.FINGERPRINT, "ro.build.tags": "release-keys", "ro.build.type": "user",
  "ro.debuggable": "0", "ro.secure": "1", "ro.serialno": "R5CR30ABCDE", "ro.boot.serialno": "R5CR30ABCDE",
  "gsm.version.baseband": "G991BXXU3AUE1", "gsm.sim.operator.alpha": "Turkcell", "gsm.sim.operator.numeric": "28601",
  "gsm.operator.alpha": "Turkcell", "gsm.operator.numeric": "28601", "gsm.sim.state": "READY",
  "ro.product.cpu.abilist": "arm64-v8a,armeabi-v7a,armeabi", "ro.bootmode": "unknown", "ro.boot.mode": "normal",
};
const SAHTE_TEL = {
  getDeviceId: "352938112345671", getImei: "352938112345671", getMeid: null,
  getSubscriberId: "286011234567890", getSimSerialNumber: "8990011234567890123",
  getLine1Number: "+905321234567", getSimOperator: "28601", getSimOperatorName: "Turkcell",
  getNetworkOperator: "28601", getNetworkOperatorName: "Turkcell", getSimCountryIso: "tr",
  getNetworkCountryIso: "tr", getSimState: 5, getPhoneType: 1, getNetworkType: 13,
};
const QEMU_IZLERI = [
  "/dev/qemu_pipe", "/dev/socket/qemud", "/dev/goldfish_pipe", "/system/lib/libc_malloc_debug_qemu.so",
  "/sys/qemu_trace", "/system/bin/qemu-props", "/dev/socket/genyd", "/dev/socket/baseband_genyd",
  "/proc/tty/drivers", "/system/lib/libdroid4x.so", "/system/bin/nox-prop", "/ueventd.android_x86.rc",
  "/x86.prop", "/ueventd.ttVM_x86.rc", "/init.ttVM_x86.rc", "/fstab.ranchu", "/fstab.goldfish",
  "/init.ranchu.rc", "/init.goldfish.rc", "/ueventd.ranchu.rc", "/data/local/tmp/frida-server",
];
const KONTROL_ANAHTAR = /qemu|goldfish|ranchu|genyd|nox|vbox|ttvm|frida|xposed|magisk|\bsu\b/i;

// ---------------- Yardımcılar -----------------------------------------------------------
function tumOverloadlar(sinif, metot, fn) {
  try {
    const C = Java.use(sinif);
    if (!C[metot]) return;
    C[metot].overloads.forEach((o) => {
      o.implementation = function (...args) { return fn.call(this, o, args); };
    });
  } catch (e) { /* sınıf bu cihazda/uygulamada yok: sessizce geç */ }
}
function izle(sinif, metot, adi, detay) {
  tumOverloadlar(sinif, metot, function (o, args) {
    let d = "";
    try { d = detay ? detay(args, this) : ""; } catch (e) {}
    kaydet("api", adi || `${sinif.split(".").pop()}.${metot}`, d);
    return o.apply(this, args);
  });
}

// ---------------- Java tarafı -----------------------------------------------------------
function javaKancalari(sahte, katman) {
  // Telefon kimliği (+ B'de sahte değer)
  Object.keys(SAHTE_TEL).forEach((m) => {
    tumOverloadlar("android.telephony.TelephonyManager", m, function (o, args) {
      kaydet("api", `Telephony.${m}`);
      if (sahte) { const v = SAHTE_TEL[m]; return v; }
      return o.apply(this, args);
    });
  });
  tumOverloadlar("android.provider.Settings$Secure", "getString", function (o, args) {
    const anahtar = String(args[1]);
    if (anahtar === "android_id") {
      kaydet("api", "Settings.ANDROID_ID");
      if (sahte) return "9f4c2a7b1e3d5f60";
    }
    return o.apply(this, args);
  });

  // Sistem özellikleri: ortam kontrolü tespiti + B'de sahteleme
  tumOverloadlar("android.os.SystemProperties", "get", function (o, args) {
    const anahtar = String(args[0]);
    if (KONTROL_ANAHTAR.test(anahtar) || anahtar.startsWith("ro.product") || anahtar.startsWith("ro.hardware"))
      kaydet("kontrol", "SystemProperties.get", anahtar);
    if (sahte && Object.prototype.hasOwnProperty.call(SAHTE_PROP, anahtar)) return SAHTE_PROP[anahtar];
    return o.apply(this, args);
  });
  tumOverloadlar("java.io.File", "exists", function (o, args) {
    const yol = String(this.getAbsolutePath());
    if (QEMU_IZLERI.includes(yol) || KONTROL_ANAHTAR.test(yol)) {
      kaydet("kontrol", "File.exists", yol);
      if (sahte) return false;
    }
    return o.apply(this, args);
  });
  izle("android.os.Debug", "isDebuggerConnected", "Debug.isDebuggerConnected");

  // Hassas davranışlar
  izle("android.telephony.SmsManager", "sendTextMessage", "SMS.gonder", (a) => a[0]);
  izle("android.telephony.SmsManager", "sendMultipartTextMessage", "SMS.gonder", (a) => a[0]);
  izle("android.telephony.SmsManager", "sendDataMessage", "SMS.gonder", (a) => a[0]);
  izle("android.location.LocationManager", "getLastKnownLocation", "Konum.son");
  izle("android.location.LocationManager", "requestLocationUpdates", "Konum.takip");
  izle("android.content.ContentResolver", "query", "Icerik.sorgu", (a) => {
    const u = String(a[0]);
    return /contacts|sms|call_log|mms|calendar|images|media/.test(u) ? u : "";
  });
  izle("dalvik.system.DexClassLoader", "$init", "DinamikKod.DexClassLoader", (a) => a[0]);
  izle("dalvik.system.InMemoryDexClassLoader", "$init", "DinamikKod.Bellekten");
  izle("dalvik.system.PathClassLoader", "$init", "DinamikKod.PathClassLoader", (a) => a[0]);
  izle("java.lang.Runtime", "exec", "Komut.calistir", (a) => a[0]);
  izle("java.lang.ProcessBuilder", "start", "Komut.calistir");
  izle("javax.crypto.Cipher", "getInstance", "Kripto.Cipher", (a) => a[0]);
  izle("android.app.ApplicationPackageManager", "getInstalledPackages", "Paketler.listele");
  izle("android.app.ApplicationPackageManager", "getInstalledApplications", "Paketler.listele");
  izle("android.app.admin.DevicePolicyManager", "lockNow", "Yonetici.kilitle");
  izle("android.app.admin.DevicePolicyManager", "resetPassword", "Yonetici.sifre");
  izle("android.media.AudioRecord", "startRecording", "Mikrofon.kayit");
  izle("android.media.MediaRecorder", "start", "Mikrofon.kayit");
  izle("android.hardware.Camera", "open", "Kamera.ac");
  izle("android.content.ClipboardManager", "getPrimaryClip", "Pano.oku");
  izle("android.accessibilityservice.AccessibilityService", "onServiceConnected", "Erisilebilirlik.bagli");
  izle("android.view.WindowManagerImpl", "addView", "Ekran.ustuneCiz");
  izle("android.app.NotificationManager", "notify", "Bildirim.goster");
  izle("android.content.pm.PackageManager", "setComponentEnabledSetting", "Simge.gizle");
  izle("android.app.ApplicationPackageManager", "setComponentEnabledSetting", "Simge.gizle");
  izle("android.webkit.WebView", "loadUrl", "WebView.yukle", (a) => a[0]);
  izle("android.webkit.WebView", "addJavascriptInterface", "WebView.jsArayuz");

  // Ağ (Java seviyesi): HTTPS olsa bile URL burada düz metin görünür
  tumOverloadlar("java.net.URL", "openConnection", function (o, args) {
    kaydet("ag", "url", this.toString());
    return o.apply(this, args);
  });

  // v2 katmanları. KURAL: kanca iki ortamda da kurulur ve AYNI olayı kaydeder; yalnızca döndürülen
  // değer B'de (ve ilgili katman açıkken) değişir. Aksi halde A ile B arasında araçtan doğan yapay
  // bir fark oluşurdu (hocanın 1. maddesi: iki ortamda aynı araçlar).
  const gpuSahte = sahte && katman.has("gpu");
  ["android.opengl.GLES20", "android.opengl.GLES30", "android.opengl.GLES31", "android.opengl.GLES32"].forEach((sinif) => {
    tumOverloadlar(sinif, "glGetString", function (o, args) {
      const ad = args[0];
      if (ad === 0x1F01) { kaydet("kontrol", "GL.renderer", sinif); if (gpuSahte) return "Mali-G78"; } // GL_RENDERER
      if (ad === 0x1F00) { kaydet("kontrol", "GL.vendor", sinif); if (gpuSahte) return "ARM"; }        // GL_VENDOR
      return o.apply(this, args);
    });
  });

  const kimlikSahte = sahte && katman.has("kimlik");
  // Sensör adı/üreticisi: emülatör "Goldfish ... / The Android Open Source Project" der, gerçek telefon yonga üreticisi.
  const SENSOR_SAHTE = {
    1: ["LSM6DSO Accelerometer", "STMicroelectronics"], 2: ["AK09918 Magnetometer", "AKM"],
    4: ["LSM6DSO Gyroscope", "STMicroelectronics"], 5: ["TMD3725 Light Sensor", "AMS"],
    6: ["LPS22HH Pressure Sensor", "STMicroelectronics"], 8: ["TMD3725 Proximity Sensor", "AMS"],
  };
  ["getName", "getVendor"].forEach((m, indeks) => {
    tumOverloadlar("android.hardware.Sensor", m, function (o, args) {
      kaydet("kontrol", `Sensor.${m}`);
      if (kimlikSahte) {
        const k = SENSOR_SAHTE[this.getType()];
        if (k) return k[indeks];
        // Haritada olmayan türler (yön, yerçekimi...): emülatör izi taşıyan adı temizle.
        const gercek = String(o.apply(this, args));
        return indeks === 0 ? gercek.replace(/Goldfish\s*/gi, "") : gercek.replace(/The Android Open Source Project/i, "Samsung Electronics");
      }
      return o.apply(this, args);
    });
  });
  // Gerçek bir Galaxy S21'de olmayan emülatör sensörleri (12: bağıl nem, 13: ortam sıcaklığı) B'de görünmez.
  // Olay iki ortamda da aynı kaydedilir; yalnızca B'de liste/değer değişir.
  const EMULATOR_SENSORLERI = [12, 13];
  tumOverloadlar("android.hardware.SensorManager", "getSensorList", function (o, args) {
    kaydet("kontrol", "Sensor.getSensorList");
    const liste = o.apply(this, args);
    if (!kimlikSahte || liste === null) return liste;
    const Sensor = Java.use("android.hardware.Sensor");
    const yeni = Java.use("java.util.ArrayList").$new();
    for (let i = 0; i < liste.size(); i++) {
      const s = Java.cast(liste.get(i), Sensor);
      if (!EMULATOR_SENSORLERI.includes(s.getType())) yeni.add(s);
    }
    return yeni;
  });
  tumOverloadlar("android.hardware.SensorManager", "getDefaultSensor", function (o, args) {
    if (EMULATOR_SENSORLERI.includes(args[0])) {
      kaydet("kontrol", "Sensor.getDefaultSensor", args[0]);
      if (kimlikSahte) return null;
    }
    return o.apply(this, args);
  });
  // Geliştirici ayarları: emülatörde USB hata ayıklama açık gelir; gerçek telefonlarda çoğunlukla kapalı.
  const ADB_BAYRAKLARI = ["adb_enabled", "development_settings_enabled"];
  tumOverloadlar("android.provider.Settings$Global", "getInt", function (o, args) {
    const anahtar = String(args[1]);
    if (ADB_BAYRAKLARI.includes(anahtar)) {
      kaydet("kontrol", "Settings.Global.getInt", anahtar);
      if (kimlikSahte) return 0;
    }
    return o.apply(this, args);
  });
  tumOverloadlar("android.os.Build", "getSerial", function (o, args) {
    kaydet("api", "Build.getSerial");
    if (kimlikSahte) return SAHTE_BUILD_EK.SERIAL;
    return o.apply(this, args);
  });

  // B: Build alanları (statik alanlar; uygulama kodu okumadan önce değiştirilir)
  if (sahte) {
    try {
      const Build = Java.use("android.os.Build");
      Object.keys(SAHTE_BUILD).forEach((f) => { try { Build[f].value = SAHTE_BUILD[f]; } catch (e) {} });
      if (kimlikSahte) {
        // CPU mimarisi: emülatör x86_64 bildirir; Galaxy S21 arm64'tür (ro.product.cpu.abilist ile tutarlı olmalı).
        const dizi = (liste) => Java.array("java.lang.String", liste);
        Object.entries(SAHTE_ABI).forEach(([f, v]) => {
          try { Build[f].value = Array.isArray(v) ? dizi(v) : v; } catch (e) {}
        });
        Object.entries(SAHTE_BUILD_EK).forEach(([f, v]) => { try { Build[f].value = v; } catch (e) {} });
      }
      const WifiInfo = Java.use("android.net.wifi.WifiInfo");
      WifiInfo.getSSID.implementation = function () { return '"Superonline_5G"'; };
    } catch (e) {}
  }
}

// ---------------- Native taraf (libc) ---------------------------------------------------
function libc(ad) {
  const m = Process.findModuleByName("libc.so");
  return m ? m.findExportByName(ad) : null;
}
function sockaddrOku(p) {
  try {
    const aile = p.readU16();
    if (aile === 2) {
      const port = (p.add(2).readU8() << 8) | p.add(3).readU8();
      const ip = [4, 5, 6, 7].map((i) => p.add(i).readU8()).join(".");
      return { ip, port };
    }
    if (aile === 10) {
      const port = (p.add(2).readU8() << 8) | p.add(3).readU8();
      const b = [];
      for (let i = 8; i < 24; i++) b.push(p.add(i).readU8());
      const v4 = b.slice(0, 10).every((x) => x === 0) && b[10] === 255 && b[11] === 255;
      return { ip: v4 ? b.slice(12).join(".") : "ipv6", port };
    }
  } catch (e) {}
  return null;
}
function nativeKancalar(sahte) {
  // Java name lookups do not go through getaddrinfo: libcore calls android_getaddrinfofornet directly.
  // These functions call each other, so only the outermost call on a thread is recorded (no double counting).
  const dnsDepth = new Map();
  for (const name of ["getaddrinfo", "android_getaddrinfofornet", "android_getaddrinfofornetcontext"]) {
    const f = libc(name);
    if (!f) continue;
    Interceptor.attach(f, {
      onEnter(a) {
        const depth = dnsDepth.get(this.threadId) || 0;
        dnsDepth.set(this.threadId, depth + 1);
        if (depth > 0) return;
        try {
          const host = a[0].isNull() ? "" : a[0].readCString();
          if (host && !/^[0-9.]+$/.test(host) && !host.includes(":")) kaydet("ag", "dns", host); // skip IP literals
        } catch (e) {}
      },
      onLeave() {
        const depth = (dnsDepth.get(this.threadId) || 1) - 1;
        if (depth > 0) dnsDepth.set(this.threadId, depth);
        else dnsDepth.delete(this.threadId);
      },
    });
  }
  const conn = libc("connect");
  if (conn) Interceptor.attach(conn, {
    onEnter(a) {
      const s = sockaddrOku(a[1]);
      if (!s) return;
      if (s.ip === "127.0.0.1" && (s.port === 27042 || s.port === 27043)) {
        kaydet("kontrol", "frida.port", s.port);
        if (sahte) a[1].add(2).writeU16(0x0100); // portu 1'e çevir -> bağlantı reddedilir
        return;
      }
      if (s.ip !== "127.0.0.1" && s.ip !== "0.0.0.0") kaydet("ag", "connect", `${s.ip}:${s.port}`);
    },
  });
  ["send", "sendto", "write"].forEach((ad) => {
    // write çok gürültülü: sadece soket gönderimlerini saymak için send/sendto yeterli
    if (ad === "write") return;
    const f = libc(ad);
    if (f) Interceptor.attach(f, {
      onLeave(r) { const n = r.toInt32(); if (n > 0) kaydet("ag", "gonderilen_bayt", n); },
    });
  });
  // Dosya yolu tabanlı emülatör kontrolleri (native kod da bu çağrıları kullanır)
  ["access", "open", "openat", "fopen", "stat", "lstat"].forEach((ad) => {
    const f = libc(ad);
    if (!f) return;
    const yolIndeksi = ad === "openat" ? 1 : 0;
    Interceptor.attach(f, {
      onEnter(a) {
        try {
          const yol = a[yolIndeksi].readCString();
          if (!yol) return;
          if (QEMU_IZLERI.includes(yol) || (KONTROL_ANAHTAR.test(yol) && !yol.startsWith("/data/app"))) {
            kaydet("kontrol", `dosya.${ad}`, yol);
            if (sahte) a[yolIndeksi] = Memory.allocUtf8String("/yok/dfa");
          }
          if (yol === "/proc/self/maps" || yol === "/proc/self/status") kaydet("kontrol", "proc.oku", yol);
        } catch (e) {}
      },
    });
  });
  // Native sistem özelliği okuma
  const spg = libc("__system_property_get");
  if (spg) Interceptor.attach(spg, {
    onEnter(a) { try { this.ad = a[0].readCString(); this.buf = a[1]; } catch (e) { this.ad = null; } },
    onLeave(r) {
      if (!this.ad) return;
      if (KONTROL_ANAHTAR.test(this.ad)) kaydet("kontrol", "native.prop", this.ad);
      if (sahte && Object.prototype.hasOwnProperty.call(SAHTE_PROP, this.ad)) {
        const v = SAHTE_PROP[this.ad];
        this.buf.writeUtf8String(v);
        r.replace(ptr(v.length));
      }
    },
  });
}

export function kur(ayar) {
  const sahte = !!ayar.sahte;
  const katman = new Set(ayar.katmanlar || []);
  nativeKancalar(sahte);
  if (Java.available) Java.perform(() => javaKancalari(sahte, katman));
  // Python bu yanıttaki katman listesini koşu notlarına yazar: paket yeniden derlenmediyse fark edilir.
  send({ t: "hazir", ortam: sahte ? "B" : "A", java: Java.available, katmanlar: [...katman].sort() });
}
