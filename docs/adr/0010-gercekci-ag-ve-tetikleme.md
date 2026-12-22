# ADR-0010: Gerçekçi sahte ağ ve zararlı akışı tetikleme (v3)

**Durum:** Kabul edildi · **Tarih:** 2026-12-22

## Bağlam

v2 ve kontrol karşılaştırması (sonuclar/v2, sonuclar/v2k) A–B farkının ortalamada tekrar gürültüsü
düzeyinde kaldığını gösterdi. Literatür (Lumus 2018, Ruggia ve ark. 2024) kaçamak davranışın zararlıların
küçük bir kısmında görüldüğünü, ve bu davranışın ancak zararlı asıl akışına geçtiğinde ölçülebildiğini
bildiriyor. Bizim kurulumumuzda zararlıların asıl akışa geçmesini engelleyen üç sorun bulundu:

1. **Cihaz kendini internetsiz sanıyordu.** Android, `generate_204` adresinden tam olarak 204 bekler.
   Eski sahte ağ her isteğe 200 döndürüyordu; ağ "doğrulanmamış" kalıyordu. "İnternet yoksa bekle" diyen
   uygulamalar hiçbir ağ işlemi yapmıyordu.
2. **HTTPS hiç çalışmıyordu.** Sertifika her açılışta yeniden üretilen, sunucu adı içermeyen ve cihazın
   güvenmediği bir sertifikaydı. Bütün şifreli bağlantılar el sıkışmada düşüyordu.
3. **Özel erişimler verilmiyordu.** `adb install -g` yalnızca çalışma zamanı izinlerini verir.
   Bankacılık trojanları Erişilebilirlik izni olmadan asıl işine başlamaz; Monkey bu ekranları geçemez.

Ayrıca "her alan adı var" cevabı bilinen bir sandbox izidir (uydurma adres sorup cevap gelirse sandbox der).

## Karar

- Sahte ağ (docker/sahte_ag): `generate_204` -> 204; istenen dosya türüne uygun küçük ama geçerli
  cevaplar; çalıştırılabilir indirmelere 404; rastgele görünen adlara NXDOMAIN (tutucu kural); sunucuya
  göre sabit 30–150 ms gecikme; kalıcı yerel CA ile her sunucu adına anında sertifika.
- Emülatör (`AG_GERCEKCI=1`): CA, sistem sertifika klasörünün üzerine bağlanan bir tmpfs ile eklenir
  (Android 11; /system'e yazılmaz, anlık görüntüye dönünce kaybolur). HTTPS kontrolü kapatılıp ağ yeniden
  doğrulanır. Notlar: `ag=v3`, `ca=ok|yok|hata`, `internet=zaten|dogrulandi|yok`.
- Tetikleme (`TETIKLE=1`): uygulama başladıktan sonra Erişilebilirlik servisleri, bildirim dinleyici,
  cihaz yöneticisi, uygunsa varsayılan SMS rolü, overlay vb. appops ve pil optimizasyonu istisnası verilir.
  Not: `tetik=erisilebilirlik:n,bildirim:n,yonetici:n,sms_rol:0|1,appops:n`.
- **Hepsi A ve B'de birebir aynı uygulanır.** Bunlar B katmanı değildir: amaç ortam farkı yaratmak değil,
  zararlının iki ortamda da asıl davranışına geçme şansını artırmaktır. Kurallar deterministiktir.

## Bilerek yapılmayanlar

- Gerçek internete çıkış: canlı zararlıyı internete açmak güvenlik riski. C2 sunucusunun gerçek komutları
  taklit edilemez; bu, sonuçların en önemli sınırı olarak raporlanır.
- Sertifika sabitleme (pinning) aşılmaz; bu uygulamalar bağlanamaz.
- Ayrı süreçte (`android:process`) çalışan servisler Frida/strace ile izlenmez (yalnızca ana süreç).

## Sonuçlar

v2/v2k koşuları eski ağla yapılmıştır ve aynen korunur. Yeni ayarlar yalnızca yeni kampanyalara (v3)
uygulanır; karşılaştırmalar kampanya içinde yapılır.
