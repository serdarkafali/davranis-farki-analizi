# ADR-0007: İkinci veri toplama kampanyası (v2)

- **Durum:** Önerildi (pilot koşudan sonra kesinleşir)
- **Tarih:** 2026-12-12

## Bağlam

Hocanın sunum geri bildirimi ve kendi incelemem, v1 verisinin bazı sınırlarını gösterdi:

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
- ARM işlemcili bilgisayar (Mac) bu kampanyada kullanılmaz.

## Uygulama notları (veri hattı)

- **Kampanya ayrımı:** `.env` içinde `KAMPANYA=v2` olunca analiz edilecek APK listesi
  `data/manifest_v2.csv`, ham kayıtlar `data/runs_v2/`, pcap'ler `data/pcap_v2/` olur. İndirme
  komutları her zaman ham `data/manifest.csv` dosyasına yazar. Böylece v1 sonuçları bozulmaz.
  Veritabanı ayrı olmalıdır (`DATABASE_URL` ile `dfa_v2`), çünkü `kosu` tablosunun tekillik anahtarı
  v1 ve v2 B koşularını çakıştırır.
- **Seçim (`dfa v2-sec`):** uyumlu APK -> paket başına tek APK -> VirusTotal süzgeci -> aile tavanı ->
  sınıf dengesi. Kurallar sonuçtan bağımsızdır (A/B farkına ya da model skoruna bakmaz); sıralama
  `SHA-256 + tohum` ile belirlenir, aynı girdi aynı kümeyi verir.
- **Paket tekrarında hangisi kalır?** Sürüme bakılmaz; anahtarı en küçük olan kalır. "En yeni sürüm"
  seçmek de sonuca bağlı olmayan bir kural olurdu ama bu, hangi sürümlerin indirilebildiğine bağlı
  olduğu için tekrarlanabilir değildir.
- **İyi huylu kaynaklar** eşit paylaştırılır (F-Droid / APKPure); biri tükenirse diğeri doldurur.
- **APKPure:** yalnızca düz APK alınır; XAPK (bölünmüş paket) reddedilir çünkü hattım tek APK kurar.
  Bu, büyük ticari uygulamaları dışarıda bırakır ve veri setindeki "popüler uygulama" oranını
  düşürür. Bu sınır raporda açıkça yazılacaktır. Engellenirse `dfa ice-aktar <klasör>` ile elle
  indirilen APK'lar aynı hattan geçirilir.
- **VirusTotal:** yalnızca SHA-256 sorgulanır (dosya yüklenmez). Tek bir motor bile "malicious"
  derse APK temiz sayılmaz. VirusTotal'ın tanımadığı dosya `bilinmiyor` olarak kalır ve varsayılan
  olarak APKPure kaynağından kabul edilmez. Ücretsiz kota (dakikada 4, günde 500) nedeniyle sonuçlar
  `data/cache/virustotal.jsonl` içinde saklanır; komut kaldığı yerden devam eder.
- **Kalan kaynak etkisi:** zararlılar hâlâ tek kaynaktan (MalwareBazaar) gelir. Bu yüzden analizde
  "kaynağı tahmin eden model" (adversarial validation) ayrıca raporlanacaktır.
