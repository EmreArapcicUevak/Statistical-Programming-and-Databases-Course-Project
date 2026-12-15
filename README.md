# Bicing, altitude, time of day and weather

Final project for PBDE (Statistical Programming and Databases, MESIO, UPC), 2026/27.

How does altitude shape bike availability at Barcelona's Bicing stations, and how do time of day and weather change it? The plan is in [APPROACH.md](APPROACH.md).

## Get the data

The data is not in this repository (it is about 600 MB). One command downloads it and builds the map:

```bash
./setup.sh
```

It needs Python 3.10 or later and 7-Zip (`brew install sevenzip` on macOS, `sudo apt install 7zip` on Linux). The script installs the Python packages, runs `ingest.py` and then `map/build_map.py`. Expect one to two minutes.

No account or token is needed: the 2024 files are public. If that ever changes, copy `.env.example` to `.env` and put your Open Data BCN token in it.

## See the map

`setup.sh` builds `map/bicing_map.html`. Open it in a browser (double-click it, or `open map/bicing_map.html` on macOS). It needs an internet connection for the background map. To rebuild it after the data changes, run `python map/build_map.py`.

## Data sources

All from [Open Data BCN](https://opendata-ajuntament.barcelona.cat/), Ajuntament de Barcelona, licence CC BY 4.0:

- [Bicing station status](https://opendata-ajuntament.barcelona.cat/data/en/dataset/estat-estacions-bicing): bikes and free docks per station, about every 5 minutes.
- [Bicing station information](https://opendata-ajuntament.barcelona.cat/data/en/dataset/informacio-estacions-bicing): location, altitude and capacity.
- [Meteorological stations](https://opendata-ajuntament.barcelona.cat/data/en/dataset/mesures-estacions-meteorologiques): daily Meteocat measurements.
