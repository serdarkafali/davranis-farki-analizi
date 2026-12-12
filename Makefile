# Sık kullanılan komutlar. Windows'ta: `uv run ...` komutlarını doğrudan yazabilirsiniz.
.PHONY: kur kontrol test bicim servisler

kur:            ## Bağımlılıkları kur ve commit öncesi denetimi etkinleştir
	uv sync --group dev
	uv run pre-commit install

kontrol:        ## CI ile aynı denetimler: lint, biçim, tip
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy

test:           ## Birim testleri
	uv run pytest -m "not integration"

bicim:          ## Biçimi düzelt
	uv run ruff check --fix .
	uv run ruff format .

servisler:      ## Veritabanı, panel ve sahte ağı başlat (ana bilgisayar)
	docker compose --profile merkez --profile ag up -d --build
