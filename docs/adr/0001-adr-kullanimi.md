# ADR-0001: Mimari kararları ADR ile kaydediyorum

- **Durum:** Kabul edildi
- **Tarih:** 2026-12-12

## Bağlam

Sunumda hoca, yaptığım bazı seçimlerin nedenini sordu ve bazı cevaplar elimde hazır değildi
(örneğin fark vektöründeki log1p dönüşümü, gruplama, ağ kısıtlaması). Kararların gerekçesi
konuşmalarda ve kafamda kalıyordu.

## Karar

Her önemli teknik karar `docs/adr/` altında kısa bir ADR (Architecture Decision Record, "mimari
karar kaydı") olarak yazılır. ADR'ler Türkçe yazılır, numaralıdır ve silinmez; bir karar
değişirse eski ADR "Yerini ADR-XXXX aldı" diye işaretlenir.

## Sonuçlar

- Rapor ve sunum, kararların gerekçesini ADR'lerden alır; tutarsızlık riski azalır.
- Yeni gelen biri (hoca dahil) "neden böyle yaptınız?" sorusunun cevabını depoda bulur.
- Her karar için birkaç dakika yazma maliyeti vardır.
