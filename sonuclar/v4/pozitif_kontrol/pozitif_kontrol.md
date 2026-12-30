# Pozitif kontrol: boru hattı bilinen kaçınmayı yakalıyor mu?

Üç zararsız test APK'sı, her ortamda 3 kez, 60 sn. `yuk_*`: gizlenen davranışın görüldüğü koşu sayısı. Ölçütler koşudan önce belirlendi.

| apk      | davranis                         |    E |   cap | yuk_A   | yuk_B   | beklenen   | sonuc   |
|:---------|:---------------------------------|-----:|------:|:--------|:--------|:-----------|:--------|
| acik     | hiçbir şeyi kontrol etmez        | 0    |     0 | 3/3     | 3/3     | E < 0.1    | GEÇTİ   |
| emulator | emülatör görürse susar           | 0.87 |     0 | 0/3     | 3/3     | E >= 0.1   | GEÇTİ   |
| arac     | Frida ya da strace görürse susar | 0    |     0 | 0/3     | 0/3     | E < 0.1    | GEÇTİ   |

Ad sorgusu (DNS) kancası: A çalışıyor, B çalışıyor


**Genel sonuç: GEÇTİ**

`arac` satırı bilinen bir sınırı gösterir: Frida ve strace iki ortamda da vardır. `yuk_A` ve `yuk_B` ikisi de 0 ise, araçları arayan bir zararlı iki ortamda da susar ve A–B farkında GÖRÜNMEZ.
