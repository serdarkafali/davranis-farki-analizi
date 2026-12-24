# ADR-0013: Güvenlik kilidi, anlamsal fark ve v4 kampanyası

**Durum:** Kabul edildi · **Tarih:** 2026-12-24 · Kurallar v4 verisi toplanmadan önce sabitlendi.

## Bağlam

1. **Güvenlik.** v1–v3'te emülatörün internete çıkışı kapalıydı, ancak `10.0.2.2` (bilgisayarın kendisi) adresinin
   bütün portları açıktı. Zararlı, bilgisayarda dinleyen servislere (PostgreSQL, panel, adb) bağlanabilirdi.
   Docker servisleri de bütün ağ kartlarında dinliyordu.
2. **Ölçüm.** D (sistem çağrısı sayılarının farkı) tespiti iyileştirmedi; A–B farkı tekrar gürültüsü düzeyindeydi.
   v3 kayıtları keşif amacıyla *anlamlı eylemler* kümesiyle yeniden ölçüldüğünde aynı ortamın tekrar gürültüsü
   0,33'ten yaklaşık 0,14'e indi ve elle doğrulanabilir vakalar göründü (Veltrix yalnızca B'de WebView yükü açtı;
   bir Ermac örneği yalnızca B'de sabit IP'li sunucusuna bağlandı).
3. **Örneklem.** Hocanın ölçütü en az 1000 APK. v2'de 676 APK'dan 567'si kullanılabildi.

## Karar

### Güvenlik (birbirinden bağımsız üç katman)
1. Her koşuda, APK kurulmadan önce emülatörde `DFA_KILIT`: yalnızca sahte ağın 80/443 portları ve sahte DNS.
   Diğer bütün TCP hedefleri sahte ağa yönlendirilir (sabit IP'li sunucular da "cevap verir"). Kilit
   `iptables -S` ile doğrulanamazsa APK kurulmaz.
2. Windows güvenlik duvarı emülatör programının dışarı çıkışını engeller (`scripts/guvenlik.ps1`).
3. Docker portları yalnızca `127.0.0.1`.

`dfa guvenlik-kontrol` bunları emülatörün içinden bağlantı deneyerek sınar. `calistir` denetim geçmeden başlamaz.

### Ölçüm
- Olaylar: yazılan/silinen/taşınan dosya, başlatılan program, ağ hedefi, hassas API (`ozellik/anlamsal.py`).
- Skor: `E = ortamlar arası ortalama Jaccard − max(A içi çap, B içi çap)`.
- **Ana hipotez (tek):** E ≥ 0,1 olan APK oranı zararlılarda iyi huylulardan yüksektir (tek yönlü Fisher, α = 0,05).
  E > 0 ve E ≥ 0,4 (Disarm) duyarlılık analizidir.
- Eşik v3 verisi görüldükten sonra seçildiği için sonuç, v3'te bulunmayan APK'larda ayrıca raporlanır.
- D için gürültü kontrolü: `D_tek` (B0 − A0) ile `AA_tek` (A1 − A0) karşılaştırılır.
- **Pozitif kontrol:** kendi yazdığımız üç zararsız APK. Emülatör görünce susan sürüm yakalanmalı, hiçbir şeyi kontrol
  etmeyen sürüm yakalanmamalı. Sınav geçilmeden v4 başlatılmaz.

### v4 kampanyası
- Paket başına tek APK, sınıf başına 600 hedef (toplam 1200), aile tavanı 65. v2'nin çalışma oranlarıyla (zararlı
  %79, iyi %88) yaklaşık 1000 kullanılabilir APK beklenir.
- Kod kopyaları elenir: paket adı farklı olsa da `classes*.dex` içeriği aynı olan APK'lardan biri kalır
  (`dataset/kod.py`). İndirilen zararlılarda böyle 14 fazladan kopya bulundu (691 tekil paketten 677 farklı kod).
- Gruplamada Android'in herkese açık test sertifikası yok sayılır: 602 aday zararlının 262'si bununla imzalı ve
  12'den fazla ilgisiz aileye ait; ortak grup sayılması çapraz doğrulama parçalarını bozuyordu.
- Tur tur koşulur (`calistir --tur 3`): önce bütün APK'lar 1 kez, sonra 2., sonra 3. kez. Erken durdurulursa her
  APK'nın tekrar sayısı dengeli kalır. Tur 1 sınıflandırma için, en az 2 tur kaçınma skoru için gerekir.

## Koşudan önce bulunan ölçüm hatası

Pozitif kontrol hazırlığında, v1–v3'te Java kodundan yapılan ad sorgularının (DNS) kaydedilmediği görüldü: yalnızca
`getaddrinfo` kancalıydı, Android'in Java katmanı ise `android_getaddrinfofornet` çağırır. v3'ün A koşularında 6669 URL
isteğine karşı 27 DNS olayı vardı. v4'te üç fonksiyon da kancalıdır (iç içe çağrı bir kez sayılır). Eski kampanyalarda
`ag_dns_*` özellikleri eksiktir; URL, bağlantı ve pcap özellikleri bundan etkilenmez.

## Sınırlar

- Hiçbir yalıtım %100 değildir: emülatörün kendisindeki bilinmeyen bir açık (VM kaçışı) bu katmanların dışındadır.
  Bilinen Android bankacılık zararlıları böyle bir yöntem kullanmaz; risk düşük ama sıfır değildir.
- Frida ve strace iki ortamda da vardır. Araçları arayan bir zararlı ikisinde de susarsa A–B farkında görünmez.
- Yönlendirme nedeniyle v4 ağ davranışı v3 ile doğrudan karşılaştırılamaz (v3'te bu bağlantılar reddediliyordu).
- Gerçek komuta sunucusu yoktur; yalnızca bağlantı denemesi ve sahte cevaptan sonraki davranış görülür.
