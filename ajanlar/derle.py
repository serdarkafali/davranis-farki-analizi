"""Frida ajanlarını tek dosyalık paketlere (bundle) derler.

Frida 17'den itibaren Java köprüsü (frida-java-bridge) script'lere otomatik eklenmiyor;
bu yüzden ajan, köprüyle birlikte paketlenmiş olarak yüklenir. Hazır paketler repoda var
(ortam_a.bundle.js, ortam_b.bundle.js). Sadece cekirdek.js'i değiştirirseniz yeniden derleyin:
    cd ajanlar && npm install && python derle.py
"""
import frida

for giris in ("ortam_a", "ortam_b"):
    derleyici = frida.Compiler()
    hatalar = []
    derleyici.on("diagnostics", hatalar.append)
    paket = derleyici.build(f"{giris}.js", project_root=".")
    open(f"{giris}.bundle.js", "w", encoding="utf-8").write(paket)
    print(giris, "tamam" if not hatalar else hatalar)
