#!/usr/bin/env bash
# Pozitif kontrol APK'larını derler (Ubuntu: apt install aapt apksigner dalvik-exchange default-jdk-headless libandroid-23-java).
# Derlenmiş APK'lar depoda hazırdır; bu betik yalnızca kaynağı değiştirirseniz gerekir.
set -euo pipefail
cd "$(dirname "$0")"
JAR=${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}
G=$(mktemp -d)
trap 'rm -rf "$G"' EXIT
mkdir -p "$G/sinif" apk
javac -nowarn -source 8 -target 8 -bootclasspath "$JAR" -encoding UTF-8 -d "$G/sinif" src/dfa/kontrol/*.java 2>&1 | grep -v "^warning\|^[0-9]* warning" || true
dalvik-exchange --dex --min-sdk-version=26 --output="$G/classes.dex" "$G/sinif"
keytool -genkeypair -keystore "$G/k.jks" -storepass kontrol -keypass kontrol -alias k -keyalg RSA -validity 9000 -dname "CN=DFA pozitif kontrol" 2>/dev/null
for tur in acik emulator arac; do
  cat > "$G/AndroidManifest.xml" <<X
<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="dfa.kontrol.$tur"
    android:versionCode="1" android:versionName="1.0">
  <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="27"/>
  <uses-permission android:name="android.permission.INTERNET"/>
  <application android:label="DFA kontrol $tur">
    <activity android:name="dfa.kontrol.AnaEkran" android:configChanges="orientation|screenSize|keyboardHidden">
      <intent-filter>
        <action android:name="android.intent.action.MAIN"/>
        <category android:name="android.intent.category.LAUNCHER"/>
      </intent-filter>
    </activity>
  </application>
</manifest>
X
  aapt package -f -M "$G/AndroidManifest.xml" -I "$JAR" -F "$G/$tur.apk"
  (cd "$G" && aapt add "$tur.apk" classes.dex >/dev/null)
  zipalign -f 4 "$G/$tur.apk" "$G/$tur.z.apk"
  apksigner sign --ks "$G/k.jks" --ks-pass pass:kontrol --out "apk/kontrol_$tur.apk" "$G/$tur.z.apk"
  apksigner verify "apk/kontrol_$tur.apk"
done
rm -f apk/*.idsig
ls -l apk
