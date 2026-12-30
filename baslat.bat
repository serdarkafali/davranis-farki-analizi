@echo off
rem Tek tikla kurulum ve calistirma: bagimliliklari kurar, web arayuzunu acar.
rem Emulator gerekmez; kayitli 987 ornek denenebilir. Ayrinti: ARAYUZ.md
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py"
%PY% --version >nul 2>nul || (
  echo Python bulunamadi. https://www.python.org/downloads/ adresinden Python 3.12 kurun,
  echo kurarken "Add python.exe to PATH" kutusunu isaretleyin ve bu dosyayi yeniden acin.
  pause
  exit /b 1
)
%PY% -m uv --version >nul 2>nul || %PY% -m pip install uv
echo Kutuphaneler kuruluyor. Ilk seferde birkac dakika surebilir...
%PY% -m uv sync || (
  echo Kurulum tamamlanamadi. Internet baglantisini denetleyip yeniden deneyin.
  pause
  exit /b 1
)
echo Arayuz aciliyor: http://localhost:8600   Kapatmak icin Ctrl+C
%PY% -m uv run python -m dfa arayuz
pause
