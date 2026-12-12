# Architecture

This document shows the big picture. The reasoning behind each decision lives in `docs/adr/`
(in Turkish).

## Components (C4 container view)

```mermaid
flowchart LR
    subgraph Data["Data collection"]
        MB[(MalwareBazaar)] --> DL[dfa veri-indir]
        FD[(F-Droid)] --> DL
        DL --> MAN[manifest.csv]
        MAN --> LOAD[dfa db-kur / loader]
    end

    subgraph Central["Main machine (Docker Compose, profile: merkez)"]
        PG[(PostgreSQL<br/>job queue + results)]
        PANEL[Panel<br/>FastAPI]
        PG --- PANEL
    end

    LOAD --> PG

    subgraph Worker["Analysis machine (x86), one per machine"]
        W[worker]
        subgraph EmuA["Emulator A (plain)"]
            FA[Frida: observe only]
            SA[strace]
        end
        subgraph EmuB["Emulator B (looks like a real phone)"]
            FB[Frida: observe + spoof]
            SB[strace]
        end
        NET[Fake network<br/>DNS + HTTP/S<br/>Docker, profile: ag]
        W --> EmuA
        W --> EmuB
        EmuA -.iptables.-> NET
        EmuB -.iptables.-> NET
    end

    PG <--> W
    W --> RAW[(Raw records<br/>strace, frida.jsonl, meta.json, pcap)]
    RAW --> FE[Feature extraction]
    FE --> MODEL[Model training and evaluation]
    MODEL --> RES[Results and report]
```

## Journey of one APK

1. A worker takes an APK from the queue (`FOR UPDATE SKIP LOCKED`).
2. Both emulators revert to a clean snapshot (`temiz_A`, `temiz_B`); clocks are synchronised.
3. The APK is installed; both environments meet at a barrier and start together.
4. Frida spawns the app suspended, the agent loads, then strace attaches.
5. Monkey taps for 180 seconds using the same seed, derived from the APK's SHA-256.
6. Records are collected and stored under `SHA-256 + environment`
   (successful / incomplete / failed are kept apart).

## Layers and responsibilities (target structure)

| Layer | Responsibility | Where it lives now (v1) |
|---|---|---|
| `dataset` | APK collection, identity extraction, manifest | `dfa/dataset` |
| `db` | Schema, queue, group IDs | `dfa/db` |
| `emulator` | AVD management, Frida/strace/Monkey flow | `dfa/emulator`, `ajanlar/` |
| `ozellik` (features) | Turning raw records into counts | `dfa/ozellik` |
| `model` | Dataset building, training, evaluation, reporting | `dfa/model` |
| `cli` | Command-line interface | `dfa/cli.py` |

Dependency rule: `cli` may call everything; `model` depends only on the output of `db` and
`ozellik`; `emulator` never depends on `model`.

## Instructor requirements and how they are met

| # | Requirement | How |
|---|---|---|
| 1 | Same version, hardware and tools | One AVD image, one agent (`kur({sahte})`), x86 only (ADR-0007) |
| 2 | 180 s, same Monkey seed | Seed = first 8 hex digits of the SHA-256 |
| 3 | Frida, strace, network recorded separately | `frida.jsonl.gz`, `strace.txt.gz`, pcap |
| 4 | Behaviour difference vector | ADR-0004 |
| 5 | Not every difference is malicious | Calibration with benign APKs |
| 6 | Clean state before each APK | Snapshot reload |
| 7 | Isolated VM, controlled network | ADR-0003 |
| 8 | SHA-256 + environment ID | Key of the `kosu` table |
| 9 | Failed/incomplete stored separately | `durum` column |
| 10 | No train/test leakage | ADR-0005 |
| 11 | Accuracy, Precision, Recall, F1, confusion matrix | `dfa egit` outputs |
| 12 | Deliver code, outputs, results | This repository |
