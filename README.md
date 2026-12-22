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

The charts show public filing signals, Medicare volume and enrollment, and a small hospital-reported rate sample. They do not represent commercial market share, confirmed self-funded employer coverage, or actual paid commercial claims. See the tables and gaps section in the HTML for methods, sources, and limitations. Source data and terminology remain subject to the originating publishers' terms; the Openpipe pipeline's software license does not change those terms.
