# Analyst Agent

An autonomous business analyst agent. Give it one or more datasets (CSV, Excel, DuckDB; Postgres and Snowflake planned) and a business question in plain English. It plans the analysis, writes and runs the SQL and Python, produces the charts, and returns a shareable executive report with methodology and caveats.

Built on Streamlit, DuckDB, and the Claude Agent SDK. Runs locally, zero infrastructure cost.

Status: in active development. Session 1 (data ingestion layer) is complete; the agentic analysis layer is next.

<!-- ![App screenshot](docs/screenshot.png) -->

## Features so far

- Multi-file upload (CSV, Excel with multi-sheet support).
- In-memory DuckDB catalog that survives Streamlit reruns.
- Sidebar panel with per-table metadata (row count, column dtypes, source file), per-table remove, and clear-all controls.
- One-click sample dataset loader (a star-schema of sales, customers, products for demos).
- Robust error handling: a bad file surfaces a clear message without crashing the session.
- Pytest smoke tests over the sanitizer, loaders, and catalog.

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
├── app.py                      # Streamlit entry point
├── src/
│   ├── catalog.py              # DuckDB catalog wrapper
│   ├── loaders.py              # CSV and Excel loaders
│   └── ui/
│       └── sidebar.py          # Sidebar dataset panel
├── scripts/
│   └── generate_samples.py     # Generate the demo datasets
├── data/
│   └── samples/                # Demo datasets (committed)
├── tests/                      # Pytest smoke tests
├── requirements.txt
└── README.md
```

## Roadmap

Session 1 shipped the ingestion layer. The remaining weeks each ship a demo-worthy feature on top:

| Week | Milestone                                                                 |
|------|---------------------------------------------------------------------------|
| 1    | Multi-file upload, DuckDB catalog, sidebar panel, sample data (done)      |
| 2    | Per-table and cross-table profiler, data dictionary, ER diagram inference |
| 3-4  | Agent core: tool registry (SQL, Python, chart), single-step answers       |
| 5-6  | Agent orchestration: multi-step plans, cross-dataset reasoning, memory    |
| 7    | Executive report builder with export to HTML and PDF                      |
| 8    | Evals harness and observability dashboard (cost, latency, quality)        |

## Why this project

Teams across data engineering, analytics, business analytics, and AI engineering all want the same capability: natural-language business questions turned into trustworthy analyses with minimal friction. This project explores how far a well-scoped agentic system can go using only free, local tools, and ships a usable demo along the way.

## Author

Ayush Ladha, Data Analyst