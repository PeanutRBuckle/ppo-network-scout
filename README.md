# PPO Network Scout

A public-data prototype for building provider networks for self-funded employer plans. The interactive dashboard and its table guide are bundled into one file: [`dist/index.html`](dist/index.html). It runs locally in a browser without a login, API key, or live requests for data. Source links point to the original publishers.

## Publish to Netlify

For a manual deploy, drop the `dist` folder into [Netlify Drop](https://app.netlify.com/drop). If importing this Git repository instead, use the repository root as the base, leave the build command blank, and publish `dist` (`netlify.toml` sets that folder). The HTML is committed, so Netlify doesn't need Python or the raw data.

## Rebuild the HTML

Requires Python 3.9+ and `curl`.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python fetch.py
python build.py
```

`manifest.json` pins the December 22, 2026 Openpipe Health release. The fetch step downloads only the Parquet tables used by the dashboard and checks their size on download, SHA-256 checksums, and row counts. `build.py` queries those tables with DuckDB and combines the templates, style sheet, and chart data into `dist/index.html`. The raw Parquet cache is not committed. Backups therefore include the built result and reproducible instructions, not a copy of the upstream data warehouse.

## Employer map data

The Employer map is a separate view in the same HTML file. `map-data.json` is the compact, minimized snapshot shipped with the build. It has grouped counts by approximate sponsor mailing city, benefit flags, total plan asset band, and reported broker labels. It omits individual filing IDs, sponsor names and EINs, street addresses, and raw ZIP codes. Asset bands are Schedule H/I total year-end plan assets, not the value or legal type of a particular trust.

To regenerate the snapshot after running `python fetch.py`, run `python make_map_data.py`, then `python build.py`. The optional generator joins the pinned Openpipe filings to the DOL 2024 Form 5500 and financial schedules on acknowledgment ID, and uses the 2024 Census ZCTA Gazetteer and state boundaries. Supplemental inputs are downloaded into the ignored `data/` directory. Their URLs and checksums are recorded in `map-data.json`; DOL's “Latest” files may change. A standard rebuild uses the committed snapshot without refetching those supplemental inputs.

The charts show public filing signals, Medicare volume and enrollment, and a small hospital-reported rate sample. They do not represent commercial market share, confirmed self-funded employer coverage, or actual paid commercial claims. See the tables and gaps section in the HTML for methods, sources, and limitations. Source data and terminology remain subject to the originating publishers' terms; the Openpipe pipeline's software license does not change those terms.
