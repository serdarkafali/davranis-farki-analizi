# ADR-0007: İkinci veri toplama kampanyası (v2)

- **Durum:** Önerildi (pilot koşudan sonra kesinleşir)
- **Tarih:** 2026-12-12

## Bağlam

Hocanın sunum geri bildirimi ve kendi incelememiz, v1 verisinin bazı sınırlarını gösterdi:

1. Aynı paket adının farklı sürümleri veri setinde bulunabiliyor.
2. İyi ve kötü sayısı dengesiz (625 zararlı, 270 iyi).
3. İyi huylular yalnızca F-Droid'den, zararlılar MalwareBazaar'dan geliyor (kaynak karışıklığı).
4. Üç farklı bilgisayar, biri ARM mimarili, kullanıldı (hocanın "aynı donanım" maddesi).
5. Tek koşu çok gürültülü; doğal değişim ölçülmedi.
6. B ortamında sensörler sabit; literatürde emülatör tespiti için yaygın bir ipucu.

## Karar (öneri)

- Veri setinde **paket adı başına tek APK** olur; yükleme aşaması bunu zorunlu kılar.
- **İyi = zararlı** sayıda ve aile başına üst sınırla dengelenir.
- İyi huylu kaynak çeşitlenir: daha fazla F-Droid + APKPure (`apkeep`) küçük bir örnekleme; hepsi
  VirusTotal ile temizlik kontrolünden geçer. Kaynak etkisi ayrıca ölçülür.
- Toplama yalnızca **x86 makinelerde** yapılır; her koşuya makine ve mimari kaydı yazılır.
- Her APK her ortamda **3 tekrar** koşulur; ortanca değer kullanılır, doğal değişim raporlanır.
- B ortamına gerçekçi sensör verisi (konum rotası, ivmeölçer titreşimi, azalan pil) ve
  `/proc/cpuinfo` ile GPU adı maskelemesi eklenir.
- Eski veri **v1** olarak saklanır; v1 ve v2 karşılaştırması rapora girer.

## Sonuçlar

- Hocanın 1., 10. maddeleri ve sunumdaki tutarsızlık eleştirileri doğrudan karşılanır.
- Bilgisayar süresi v1'in birkaç katı olur; önce 50 APK'lık pilotla süre ölçülür.
- Enes'in ARM bilgisayarı bu kampanyada kullanılmaz.
