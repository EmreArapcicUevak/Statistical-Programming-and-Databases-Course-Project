"""Build the interactive station map (bicing_map.html) from the Parquet files.

Run after ingest.py:  python map/build_map.py

The page shows, for every station, the average number of mechanical and electric
bikes available in each half hour of a typical weekday and weekend day of 2024.
"""

import json
from pathlib import Path

import duckdb

HERE = Path(__file__).parent
DATA = HERE.parent / "data"

con = duckdb.connect()
con.sql("SET TimeZone = 'Europe/Madrid'")

profile = con.sql(f"""
    SELECT station_id,
           (isodow(ts) > 5)::INT AS weekend,
           hour(ts) * 2 + minute(ts) // 30 AS bin,
           avg(mechanical) AS mech,
           avg(ebike) AS ebike,
           avg(num_docks_available) AS docks
    FROM '{DATA}/status/*.parquet'
    WHERE status = 'IN_SERVICE' AND is_installed = 1 AND is_renting = 1 AND is_returning = 1
    GROUP BY ALL
""").df()

stations = con.sql(f"""
    SELECT station_id, name, lat, lon, altitude, capacity
    FROM '{DATA}/stations.parquet'
    WHERE lat IS NOT NULL AND lon IS NOT NULL AND altitude IS NOT NULL AND capacity IS NOT NULL
    ORDER BY station_id
""").df()

# Keep stations that have data in all 96 cells (2 day types x 48 half hours).
complete = profile.groupby("station_id").size()
stations = stations[stations.station_id.isin(complete[complete == 96].index)].reset_index(drop=True)
order = {sid: i for i, sid in enumerate(stations.station_id)}
profile = profile[profile.station_id.isin(order)]


def cube(col: str) -> list:
    """[day type][half hour][station] -> value x 10, as integers to keep the file small."""
    out = [[[0] * len(order) for _ in range(48)] for _ in range(2)]
    for sid, we, b, v in zip(profile.station_id, profile.weekend, profile.bin, profile[col]):
        out[we][b][order[sid]] = round(v * 10)
    return out


payload = {
    "stations": [
        [int(r.station_id), r["name"], round(r.lat, 5), round(r.lon, 5), int(r.altitude), int(r.capacity)]
        for _, r in stations.iterrows()
    ],
    "mech": cube("mech"),
    "ebike": cube("ebike"),
    "docks": cube("docks"),
}

html = (HERE / "template.html").read_text(encoding="utf-8")
html = html.replace("/*DATA*/null", json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
out = HERE / "bicing_map.html"
out.write_text(html, encoding="utf-8")
print(f"{len(stations)} stations -> {out} ({out.stat().st_size / 1e6:.1f} MB)")
