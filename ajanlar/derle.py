"""Frida ajanlarını tek dosyalık paketlere (bundle) derler.

Frida 17'den itibaren Java köprüsü (frida-java-bridge) script'lere otomatik eklenmiyor;
bu yüzden ajan, köprüyle birlikte paketlenmiş olarak yüklenir. Hazır paketler repoda var
(ortam_a.bundle.js, ortam_b.bundle.js, yoklama.bundle.js). Sadece cekirdek.js'i değiştirirseniz yeniden derleyin:
    cd ajanlar && npm install && python derle.py
"""

import frida

for giris in ("ortam_a", "ortam_b", "yoklama"):
    derleyici = frida.Compiler()
    hatalar = []
    derleyici.on("diagnostics", hatalar.append)
    paket = derleyici.build(f"{giris}.js", project_root=".")
    with open(f"{giris}.bundle.js", "w", encoding="utf-8") as f:
        f.write(paket)
    print(giris, hatalar or "tamam")
