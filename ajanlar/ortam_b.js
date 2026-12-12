import { kur } from "./cekirdek.js";
// Hangi gerçekçilik katmanlarının açık olduğunu Python, ajan yüklendikten hemen sonra bildirir.
// Kancalar ancak bu mesajdan sonra kurulur; mesaj gelmezse hiçbir şey kurulmaz ("hazir" gelmez, Python uyarı yazar).
recv("ayar", (m) => kur({ sahte: true, katmanlar: m.katmanlar }));
