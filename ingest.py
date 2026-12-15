"""Download one year of Bicing data and the matching weather file from Open Data BCN.

Run once from this folder:  python ingest.py

Output (all under data/, which is not tracked by git):
  data/raw/                   the monthly .7z archives, kept so reruns skip the download
  data/status/2024_MM.parquet station status snapshots, one file per month
  data/stations.parquet       one row per station (location, altitude, capacity)
  data/weather_2024.csv       daily Meteocat measurements, as published

Needs the `duckdb` package and a 7-Zip command line tool (7zz, 7z or 7za).

The 2024 history files are public, so no access token is needed. If the portal
ever asks for one, put it in a file called .env next to this script
(see .env.example) and it is sent with every request.
"""

import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

import duckdb

YEAR = 2024
API = "https://opendata-ajuntament.barcelona.cat/data/api/3/action/package_show?id="
DATA = Path(__file__).parent / "data"
RAW = DATA / "raw"
STATUS = DATA / "status"


def headers() -> dict[str, str]:
    """Request headers, with the portal token if one is set in .env or the environment."""
    env = Path(__file__).parent / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip("'\""))
    out = {"User-Agent": "Mozilla/5.0"}
    if os.environ.get("BCN_OPENDATA_TOKEN"):
        out["Authorization"] = os.environ["BCN_OPENDATA_TOKEN"]
    return out


def fetch(url: str, dest: Path) -> Path:
    """Download url to dest unless it is already there."""
    if not dest.exists():
        print(f"  downloading {dest.name}")
        req = urllib.request.Request(url, headers=headers())
        tmp = dest.with_suffix(dest.suffix + ".part")
        with urllib.request.urlopen(req, timeout=300) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        tmp.rename(dest)
    return dest


def resources(dataset: str) -> dict[str, str]:
    """Map resource name -> download URL for one dataset on the portal."""
    req = urllib.request.Request(API + dataset, headers=headers())
    with urllib.request.urlopen(req, timeout=60) as r:
        return {x["name"].strip(): x["url"] for x in json.load(r)["result"]["resources"]}


def extract(archive: Path, folder: Path) -> Path:
    """Extract the single CSV inside a .7z archive and return its path."""
    tool = next((t for t in ("7zz", "7z", "7za") if shutil.which(t)), None)
    if tool is None:
        raise SystemExit("No 7-Zip tool found. On macOS: brew install sevenzip")
    subprocess.run([tool, "x", "-y", f"-o{folder}", str(archive)], check=True, stdout=subprocess.DEVNULL)
    return next(folder.glob("*.csv"))


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    STATUS.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    status_urls = resources("estat-estacions-bicing")
    info_urls = resources("informacio-estacions-bicing")
    con.sql("CREATE TABLE stations_monthly (month INT, station_id INT, name VARCHAR, lat DOUBLE, "
            "lon DOUBLE, altitude DOUBLE, capacity INT, post_code VARCHAR)")

    for month in range(1, 13):
        tag = f"{YEAR}_{month:02d}_"
        print(tag.rstrip("_"))

        # Station status: about 4.4 million rows per month.
        out = STATUS / f"{YEAR}_{month:02d}.parquet"
        if not out.exists():
            name = next(n for n in status_urls if n.startswith(tag) and "ESTACIONS" in n)
            archive = fetch(status_urls[name], RAW / name)
            with tempfile.TemporaryDirectory(dir=DATA) as tmp:
                csv = extract(archive, Path(tmp))
                # Each file also holds a few snapshots from the neighbouring months,
                # so keep only the rows whose local time falls in this month.
                con.sql(f"""
                    COPY (
                        SELECT station_id::INT AS station_id,
                               to_timestamp(last_updated) AS ts,
                               to_timestamp(last_reported) AS last_reported,
                               num_bikes_available::INT AS num_bikes_available,
                               "num_bikes_available_types.mechanical"::INT AS mechanical,
                               "num_bikes_available_types.ebike"::INT AS ebike,
                               num_docks_available::INT AS num_docks_available,
                               status,
                               is_installed::INT AS is_installed,
                               is_renting::INT AS is_renting,
                               is_returning::INT AS is_returning
                        FROM read_csv('{csv}', nullstr='NA')
                        WHERE station_id IS NOT NULL
                          AND year(to_timestamp(last_updated) AT TIME ZONE 'Europe/Madrid') = {YEAR}
                          AND month(to_timestamp(last_updated) AT TIME ZONE 'Europe/Madrid') = {month}
                        ORDER BY ts, station_id
                    ) TO '{out}' (FORMAT parquet, COMPRESSION zstd)
                """)

        # Station information: the same few hundred rows repeated every few minutes,
        # so keep one row per station (the latest of the month).
        name = next(n for n in info_urls if n.startswith(tag) and "INFORMACIO" in n)
        archive = fetch(info_urls[name], RAW / name)
        with tempfile.TemporaryDirectory(dir=DATA) as tmp:
            csv = extract(archive, Path(tmp))
            con.sql(f"""
                INSERT INTO stations_monthly
                SELECT {month}, station_id,
                       arg_max(name, last_updated), arg_max(lat, last_updated),
                       arg_max(lon, last_updated), arg_max(altitude, last_updated),
                       arg_max(capacity, last_updated), arg_max(post_code, last_updated)
                FROM read_csv('{csv}', nullstr='NA')
                WHERE station_id IS NOT NULL
                GROUP BY station_id
            """)

    con.sql(f"""
        COPY (
            SELECT station_id,
                   arg_max(name, month) AS name,
                   arg_max(lat, month) AS lat,
                   arg_max(lon, month) AS lon,
                   arg_max(altitude, month) AS altitude,
                   arg_max(capacity, month) AS capacity,
                   arg_max(post_code, month) AS post_code,
                   count(*) AS months_listed
            FROM stations_monthly GROUP BY station_id ORDER BY station_id
        ) TO '{DATA / "stations.parquet"}' (FORMAT parquet)
    """)

    weather = resources("mesures-estacions-meteorologiques")
    fetch(weather[f"{YEAR}_MeteoCat_Detall_Estacions.csv"], DATA / f"weather_{YEAR}.csv")

    print(con.sql(f"SELECT count(*) AS status_rows, count(DISTINCT station_id) AS stations, "
                  f"min(ts) AS first, max(ts) AS last FROM '{STATUS}/*.parquet'"))
    print(con.sql(f"SELECT count(*) AS stations FROM '{DATA / 'stations.parquet'}'"))


if __name__ == "__main__":
    main()
