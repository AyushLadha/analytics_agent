# Analyst Agent

An autonomous business analyst agent. Give it one or more datasets (CSV, Excel, DuckDB; Postgres and Snowflake planned) and a business question in plain English. It plans the analysis, writes and runs the SQL and Python, produces the charts, and returns a shareable executive report with methodology and caveats.

Built on Streamlit, DuckDB, and the Claude Agent SDK. Runs locally, zero infrastructure cost.

Status: in active development. Session 1 (data ingestion layer) is complete; the agentic analysis layer is next.


## Features so far

- Multi-file upload (CSV, Excel with multi-sheet support).
- In-memory DuckDB catalog that survives Streamlit reruns.
- Automatic per-table profiling: types, null %, distinct counts, numeric/string/temporal stats, primary key candidates, grain hint, duplicate row detection.
- Sidebar panel with per-table metadata and rich column profiles (🔑 badges for PK candidates, inline enumeration of low-cardinality values).
- Auto-generated markdown Data Dictionary (overview + per-table sections) with a download button. Same content will later become the context payload the agent reads at planning time.
- One-click sample dataset loader (a star-schema of sales, customers, products for demos).
- Robust error handling: a bad file surfaces a clear message without crashing the session.
- Pytest coverage over the sanitizer, loaders, catalog, profiler, and dictionary generator (41 tests).

## Run locally

Requirements: Python 3.11 or newer.

Clone and set up:

```bash
git clone https://github.com/AyushLadha/analytics_agent.git
cd analytics_agent
python -m venv .venv
source .venv/bin/activate          # macOS / Linux
# .venv\Scripts\Activate.ps1       # Windows PowerShell
pip install -r requirements.txt
```

Generate the sample datasets (one-time):

```bash
python scripts/generate_samples.py
```

Run the app:

```bash
streamlit run app.py
```

Then open http://localhost:8501 in your browser. Upload your own CSV or Excel file, or click "Load sample datasets" to see the demo.

## Run the tests

```bash
pytest
```

## Project structure

```
analytics_agent/
├── app.py                          # Streamlit entry point
├── src/
│   ├── catalog.py                  # DuckDB catalog wrapper
│   ├── loaders.py                  # CSV and Excel loaders
│   ├── profiler.py                 # Per-column and per-table profiler
│   ├── data_dictionary.py          # Markdown dictionary generator
│   └── ui/
│       └── sidebar.py              # Sidebar dataset panel with cached profiles
├── scripts/
│   └── generate_samples.py         # Generate the demo datasets
├── data/
│   └── samples/                    # Demo datasets (committed)
├── tests/                          # Pytest suite (41 tests)
├── requirements.txt
└── README.md
```

## Roadmap

| Week | Milestone                                                                              | Status     |
|------|----------------------------------------------------------------------------------------|------------|
| 1    | Multi-file upload, DuckDB catalog, sidebar panel, sample data                          | Shipped    |
| 2    | Per-table profiler, grain hints, PK detection, markdown data dictionary with UI tab    | Shipped    |
| 3    | Cross-table profiler: FK inference, referential integrity, Mermaid ER diagram          | Next       |
| 4    | Agent core: tool registry (SQL, Python, chart), single-step answers                    | Planned    |
| 5-6  | Agent orchestration: multi-step plans, cross-dataset reasoning, memory                 | Planned    |
| 7    | Executive report builder with export to HTML and PDF                                   | Planned    |
| 8    | Evals harness and observability dashboard (cost, latency, quality)                     | Planned    |

## Why this project

Teams across data engineering, analytics, business analytics, and AI engineering all want the same capability: natural-language business questions turned into trustworthy analyses with minimal friction. This project explores how far a well-scoped agentic system can go using only free, local tools, and ships a usable demo along the way.

## Author

Ayush Ladha, Data Analyst