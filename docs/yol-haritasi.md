# Yol haritası

Her milestone GitHub'da bir milestone olarak açılır; işler issue, değişiklikler PR olur.

| Milestone | İçerik | Emülatör gerekir mi? |
|---|---|---|
| **M0: Temel** | pyproject + uv, ruff/mypy, CI, ADR'ler, testler, v1 etiketi | Hayır |
| **M1: Mevcut veriyle düzeltmeler** | Dengesizliğe dayanıklı metrikler (MCC, PR-AUC), güven aralıkları, A vs A+D testi, aile dışarıda testi, kaynak ve makine kontrolü, veri akış hunisi, aile × aşama tablosu, erken durdurma ve eğitim eğrileri | Hayır |
| **M2: Altyapı** | Alembic göçleri, MinIO (ham kayıtlar), MLflow (deney takibi), ortam parmak izi, sklearn Pipeline, İngilizce adlandırma (ADR-0006) | Hayır |
| **M3: Yeni deneyler** | Tekilleştirilmiş ve dengeli v2 veri seti, gerçekçi sensörler, sinkhole ağ, tekrarlı koşular (ADR-0007), `dfa doctor`, tek komut kurulum | Evet (x86) |
| **M4: Gözlemlenebilirlik ve rapor** | Prometheus + Grafana, structlog, rapor ve veri akışının MLflow'dan otomatik üretimi | Kısmen |

## Hoca geri bildirimi izleme

Hocanın her eleştirisi bir satır olarak izlenir; kapanış durumu rapora girer.

| Eleştiri | Plan | Milestone | Durum |
|---|---|---|---|
| Sensörler sabit, gerçekçi olsun | Konum rotası, ivmeölçer titreşimi, azalan pil | M3 | Açık |
| Eğitim/test süreleri, epoch, eğriler | Erken durdurma, eğitim ve öğrenme eğrileri, süre tablosu | M1 | Açık |
| Aynı paketin farklı sürümü olmasın | Yüklemede paket tekilleştirme ve hata kontrolü | M3 (veri), M1 (mevcut veriyi süzme) | Açık |
| İyi ve kötü sayısı eşit olsun | Dengeleme, aile başına üst sınır | M3 | Açık |
| 1100 → 895 → 395 tutarsız | Otomatik veri akış hunisi; grup sayısı ayrı ve açıklamalı | M1 | Açık |
| Aile dağılımı, aşama aşama | Aile × aşama tablosu (indirildi / uyumlu / çalıştı / modele girdi) | M1 | Açık |
| "Sizde nasıl çalışıyorsa bende de öyle" | `make kur`, `dfa doctor`, örnek veri ile demo | M3 | Açık |
| "Neden 10'dan çıkarıyorsunuz?" | log1p açıklaması ve örnek hesap (ADR-0004) | M0 | Yazıldı |
