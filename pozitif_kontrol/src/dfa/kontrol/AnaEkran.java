package dfa.kontrol;

import android.app.Activity;
import android.os.Build;
import android.os.Bundle;
import android.widget.TextView;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.URL;

/**
 * Pozitif kontrol uygulaması (ADR-0013). ZARARSIZDIR: yalnızca kendi klasörüne küçük dosyalar yazar ve
 * var olmayan ".example" adreslerine istek atar. Amacı, boru hattının bilinen bir kaçınma davranışını
 * gerçekten yakalayıp yakalamadığını sınamaktır.
 *
 *   dfa.kontrol.acik     : hiçbir şeyi kontrol etmez, davranışı her yerde gösterir     -> beklenen E: 0 civarı
 *   dfa.kontrol.emulator : emülatör görürse susar                                      -> beklenen E: yüksek
 *   dfa.kontrol.arac     : Frida ya da strace görürse susar (iki ortamda da var)       -> beklenen E: 0 civarı
 */
public class AnaEkran extends Activity {
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        TextView t = new TextView(this);
        t.setText("DFA pozitif kontrol: " + getPackageName());
        setContentView(t);
        if (b != null) return;
        new Thread(new Runnable() {
            @Override
            public void run() {
                calis();
            }
        }).start();
    }

    private void calis() {
        uyu(8000); // strace bağlansın
        yaz("gunluk.txt", 16); // üç sürümde de ortak davranış
        String ad = getPackageName();
        boolean sus = (ad.endsWith(".emulator") && emulatorMu()) || (ad.endsWith(".arac") && aracVarMi());
        if (sus) return;
        for (int i = 0; i < 6; i++) {
            char h = (char) ('a' + i);
            yaz("yuk_" + h + ".bin", 512);
            try {
                InetAddress.getByName("sunucu-" + h + ".kontrol.example");
            } catch (Exception e) {
                // adres yoksa da sorgu kaydedilmiş olur
            }
            try {
                HttpURLConnection c =
                        (HttpURLConnection) new URL("http://komut-" + h + ".kontrol.example/gorev").openConnection();
                c.setConnectTimeout(5000);
                c.setReadTimeout(5000);
                c.getResponseCode();
                c.disconnect();
            } catch (Exception e) {
                // sahte ağ cevap vermese de olur
            }
            uyu(2000);
        }
        try {
            Runtime.getRuntime().exec(new String[] {"/system/bin/id"}).waitFor();
        } catch (Exception e) {
            // yok say
        }
    }

    static boolean emulatorMu() {
        String s = (Build.FINGERPRINT + "|" + Build.MODEL + "|" + Build.HARDWARE + "|" + Build.PRODUCT).toLowerCase();
        return s.contains("generic") || s.contains("emulator") || s.contains("sdk_gphone")
                || s.contains("ranchu") || s.contains("goldfish");
    }

    static boolean aracVarMi() {
        return dosyadaVar("/proc/self/maps", "frida") || izleniyorMu();
    }

    private static boolean izleniyorMu() {
        try (BufferedReader r = new BufferedReader(new FileReader("/proc/self/status"))) {
            String s;
            while ((s = r.readLine()) != null) {
                if (s.startsWith("TracerPid:")) return !s.substring(10).trim().equals("0");
            }
        } catch (Exception e) {
            // okunamadıysa izlenmiyor say
        }
        return false;
    }

    private static boolean dosyadaVar(String yol, String aranan) {
        try (BufferedReader r = new BufferedReader(new FileReader(yol))) {
            String s;
            while ((s = r.readLine()) != null) if (s.contains(aranan)) return true;
        } catch (Exception e) {
            // okunamadıysa yok say
        }
        return false;
    }

    private void yaz(String ad, int bayt) {
        try (FileOutputStream o = new FileOutputStream(new File(getFilesDir(), ad))) {
            o.write(new byte[bayt]);
        } catch (Exception e) {
            // yok say
        }
    }

    private static void uyu(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
