# ADR-0003: Gerçek internet yerine kontrollü sahte ağ

- **Durum:** Kabul edildi (sinkhole ile genişletilmesi Önerildi, bkz. Sonuçlar)
- **Tarih:** 2026-12-12 (karar 2026-12-09'da uygulandı)

## Bağlam

Zararlı yazılım çalıştırıyoruz. Hocanın 7. maddesi izole VM ve kontrollü ağ istiyor. Ayrıca gerçek
internet ortamdan bağımsız farklar üretir: komut sunucusu (C2) bir ortamda cevap verirken
diğerinde vermeyebilir, içerik zamanla değişir. Bu, ortam farkını ölçmemizi bozar.

## Karar

Ağ iki katmanda kontrol edilir:

1. **Sahte DNS ve sunucu** (`docker/sahte_ag/sahte_ag.py`): her alan adına `10.0.2.2` döner;
   HTTP/HTTPS istekleri `200 OK` alır.
2. **iptables** (emülatörün içinde, `dfa/emulator/yonetici.py` → `_ortak_kurulum`): yalnızca
   `10.0.2.2`, `10.0.2.3`, `10.0.2.15` ve yerel arayüze izin verilir; diğer her paket DROP edilir.

İki ortam (A ve B) birebir aynı ağ kurulumunu kullanır.

## Düşünülen seçenekler

1. **Gerçek internet:** gerçekçi, ama güvensiz ve tekrarlanamaz.
2. **Yalnızca sahte DNS:** doğrudan IP ile bağlananlar kaçar.
3. **İki katman (seçilen).**

## Sonuçlar

- Trafik emülatör dışına çıkmadığı için pcap neredeyse boş kaldı (toplam ~1,8 MB). Ağ bilgisini
  uygulamanın içinden Frida ile ölçüyoruz. Bu yüzden pcap özellikleri modele bilgi katmıyor.
- Gerçek C2 cevabı beklenen davranışlar (ikinci aşama indirme, komut bekleme) görülemez; bulduğumuz
  fark bu yönüyle bir alt sınırdır. Raporda sınırlama olarak belirtilir.
- **Önerilen genişletme:** DROP yerine `DNAT` ile her dış IP'yi sahte sunucuya yönlendirmek
  (sinkhole) ve trafiği tek noktada kaydetmek. Bu, pcap'i anlamlı kılar. Pilot koşuyla denenecek.
