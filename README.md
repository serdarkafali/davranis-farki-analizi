# Detecting Behavioural Differences of Android Apps Across Analysis Environments

*(Turkish title: Farklı Android Analiz Ortamlarında Davranış Farklılıklarının Tespiti)*

[![CI](https://github.com/serdarkafali/davranis-farki-analizi/actions/workflows/ci.yml/badge.svg)](https://github.com/serdarkafali/davranis-farki-analizi/actions/workflows/ci.yml)

BMT440 Mobile Security course project: Serdar Kafalı, Harun Reşit Mercan, Enes Özmekik.

> **Step-by-step setup (Turkish):** [KURULUM.md](KURULUM.md) · **Frida hooks:** [docs/kancalar.md](docs/kancalar.md)
> **Docs:** [Architecture](docs/architecture.md) · [Roadmap](docs/roadmap.md) · [Decision records (ADR, Turkish)](docs/adr/) · [Contributing](CONTRIBUTING.md)
> **Versions:** the code shown in the course presentation is the `v1` snapshot (first commit after the initial README). Development continues on `main`.

The same APK runs for 180 s in two identical emulators at the same time, with the same Monkey seed.

- **Environment A:** a standard emulator.
- **Environment B:** the same image plus realistic user traces (contacts, SMS, call log, photos,
  battery) and Frida-based device-identity spoofing (Samsung S21, Turkcell SIM, QEMU traces hidden).

strace, Frida and network records are collected in both environments. A behaviour difference vector
(`D = log1p(B) − log1p(A)`, see [ADR-0004](docs/adr/0004-ortam-farki-vektoru.md)) is built from them and a machine-learning
model classifies each APK.

## Campaigns and main results

| Campaign | Setup | Result |
|---|---|---|
| v1 | 895 APKs incl. repeated packages | A+B F1 0.892; drops to 0.868 when each package is kept once (duplicates inflated it) |
| v2 | 676 APKs, one per package, balanced, family cap 30, realistic B | A F1 0.828, A+D 0.830 (p = 0.94): the difference vector does not improve a single-environment model |
| v2k | Same 100 APKs, B layers off (control) | Mean A–B difference stays at re-run noise level (0.27 vs 0.28) |
| v3 | Same 100 APKs, realistic network, triggers, 3 repeats per environment | Probe: 0/36 known emulator checks fire in B (23/36 in A). Per-sample evasion: 17 % of malware vs 8 % of benign (p = 0.31); 18 malware-only behaviour differences, none in benign apps |
| v4 | 1200 APKs with unique package and code, balanced, isolation lock, responsive fake network | A F1 0.925 (MCC 0.87); A+D adds nothing (p = 0.62); D is no better than an A–A noise difference (p = 0.74). Optimistic for store apps: 36 % false alarms on 22 APKPure apps vs 1.7 % on F-Droid. Rounds 2–3 are incomplete |

Full report (Turkish): [docs/rapor/BMT440_Proje_Raporu_v4.pdf](docs/rapor/BMT440_Proje_Raporu_v4.pdf). Reproduce the v4 tables without an emulator or database: `uv run python scripts/v4_rapor.py`.


## Try it: web interface

```powershell
uv run python -m dfa arayuz        # http://localhost:8600 (or double-click baslat.bat on Windows)
```

- **Recorded samples (no emulator needed):** pick any of the 987 usable APKs. The APK and its relatives are removed from
  the training set, the model is retrained on the rest, and the verdict, the score, the most influential records and the
  A/B comparison are shown.
- **Live analysis:** upload an APK. It runs for 180 s in both emulators and the model scores the recording (5–6 min).
  Setup steps: [ARAYUZ.md](ARAYUZ.md); it refuses to start if the network isolation cannot be verified.

Full tables: `sonuclar/<campaign>/`. Decision records explain every choice ([docs/adr](docs/adr/)).

## Architecture

```
            ┌────────────────────── Main machine (Docker) ──────────────────────────┐
APKs ─────► │ PostgreSQL (apk + kosu tables, job queue)   Panel :8000 (monitor+APKs) │
            └──────────────▲──────────────────────────────────────────▲──────────────┘
                           │ FOR UPDATE SKIP LOCKED                   │ APK download
   Every machine:   worker (pair 0) ... worker (pair N-1)  ◄─────────┘
                     │  Emulator A ──┐  same AVD, -read-only, temiz_A / temiz_B snapshots
                     │  Emulator B ──┘  Frida agent + strace + -tcpdump, same-seed Monkey
                     └► Fake network (Docker): DNS -> 10.0.2.2, HTTP/HTTPS 200 OK (controlled, deterministic)
Then: ozellik-cikar -> egit -> sonuclar/rapor.md + plots
```

See [docs/architecture.md](docs/architecture.md) for the full diagram.

## Instructor requirements → where they are met

| # | Requirement | Code |
|---|---|---|
| 1 | Everything identical except the studied difference | `emulator/yonetici.py`: single AVD, `-read-only` copies, same RAM/CPU |
| 2 | 180 s + same Monkey seed | `kosucu.py`: `monkey_seed(sha256)`, `ANALIZ_SURESI` |
| 3 | Frida, strace, network recorded separately | `data/runs/<sha>/<A\|B>/frida.jsonl.gz, strace.txt.gz, meta.json` + pcap |
| 4 | Difference vector | `model/veri.py`: `D = log1p(B) − log1p(A)` |
| 5 | Validate with benign apps | `egitim.py`: difference calibration, hiding analysis, environment detector, network validation |
| 6 | Clean start | `snapshot load temiz_<env>` before every APK |
| 7 | Isolated VM, controlled network | `docker/sahte_ag` + in-emulator iptables |
| 8 | Match by SHA-256 + environment ID | `kosu` table: `(sha256, ortam, tekrar, sure_hedef)` is unique |
| 9 | Failed/incomplete stored separately | `kosu.durum` (basarili / eksik / basarisiz) + `basarisiz_indirmeler.csv` |
| 10 | No train/test leakage | Group by package name and signing certificate (`grup_id`) + StratifiedGroupKFold |
| 11 | Accuracy, Precision, Recall, F1, confusion matrix | `egitim.py` + `karisiklik_*.png` |
| 12 | Code + outputs + results | This repo + `data/` + `sonuclar/` |

Extras: SHAP (`shap_ozet.png`), ablation (`3_ablation.csv`), timing (`sure-kosusu` + `sure-deneyi`),
source check (`8_kaynak.csv`), repeatability (`tekrar-kosusu` + `tekrar-deneyi`).

> The CLI commands and module names are still Turkish (the v1 names). They will be renamed to
> English in a separate change ([ADR-0006](docs/adr/0006-adlandirma-ve-dil-politikasi.md)).

## Development

```bash
make setup    # install dependencies (uv) and pre-commit hooks
make check    # ruff + mypy, same as CI
make test     # unit tests
```

## Setup (Windows, every machine)

1. Python 3.12 + `pip install -r requirements.txt` (a `.venv` in PyCharm), or `uv sync`.
2. Android Studio → SDK Manager:
   - SDK Platforms → Android 11.0 (R) → **Google APIs Intel x86_64 Atom System Image**
   - SDK Tools → **Android SDK Command-line Tools (latest)**, Android Emulator, Platform-Tools
3. Docker Desktop.
4. `copy .env.example .env` and edit it.

## Run order

```powershell
# 0) Data (done)
python -m dfa veri-indir

# 1) Backend (main machine)
docker compose --profile merkez --profile ag up -d --build
python -m dfa db-kur

# 2) Emulator snapshots (once per machine)
python -m dfa emu-hazirla
python -m dfa emu-test          # 30 s smoke test

# 3) Bulk analysis (Ctrl+C stops it; running again resumes where it left off)
python -m dfa calistir
python -m dfa durum             # or http://localhost:8000

# 4) Features + model
python -m dfa ozellik-cikar
python -m dfa egit              # sonuclar/rapor.md

# 5) Extra experiments (small samples)
python -m dfa tekrar-kosusu --apk-sayisi 10 --tekrar 3
python -m dfa sure-kosusu --apk-sayisi 30
python -m dfa ozellik-cikar
python -m dfa tekrar-deneyi
python -m dfa sure-deneyi
```

## Code layout

```
ajanlar/            Frida agent (cekirdek.js) + compiled bundles (ortam_a/b.bundle.js)
docker/sahte_ag     Controlled network: fake DNS + HTTP/HTTPS
docker/panel        Monitoring panel + APK distribution (FastAPI)
dfa/dataset         MalwareBazaar + F-Droid download, SDK/ABI filter
dfa/db              PostgreSQL schema, job queue, manifest loading and grouping
dfa/emulator        adb, emulator/snapshot management, single run, paired workers
dfa/ozellik         strace / Frida / pcap feature extraction
dfa/model           Difference vector, models, threshold tuning, experiments, SHAP
```

## Safety notes

- Malware is stored as password-protected ZIPs (password: `infected`). It is unpacked into
  `data/tmp` only during analysis and deleted afterwards. If Windows Defender removes these files,
  add only `data\tmp` to the Defender exclusions.
- Three independent isolation layers (in-guest firewall lock verified before every install, a Windows Firewall
  outbound block on the emulator, services bound to 127.0.0.1) are described in
  [ADR-0013](docs/adr/0013-guvenlik-kilidi-ve-v4.md). `python -m dfa guvenlik-kontrol` tests them from inside
  the emulator; bulk runs refuse to start if a check fails.
- The emulator has no internet access. All DNS and HTTP(S) requests go to the fake network service.
