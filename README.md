# MaintainRec — Maintenance Record & Recommendation System

An LRE FORCE-like maintenance tracking and analysis platform for multi-asset, multi-manufacturer sites (Wind / Solar / Battery Storage). Built with FastAPI + SQLite + Jinja2 HTMX/Vanilla JS. Zero external dependencies - runs via a single `python main.py` command on any local LAN.

## Quick Start

```bash
cd /home/sirjessem/Documents/Projects/maintrec
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python seed.py        # Seed demo data (4 sites, 10 assets, 8 cases, 8 rules)
./run.sh              # Starts server on port 8100
```

Open http://localhost:8100 in any browser. On LAN, use your machine's IP.

## Architecture

- **Backend**: FastAPI + SQLAlchemy ORM (SQLite, upgrade path to PostgreSQL)
- **Frontend**: Jinja2 templates + responsive CSS + vanilla JS (tablet-friendly)
- **Pattern Matching**: Jaccard similarity on symptom sets + rules engine for predictive advice
- **Data Import**: CSV upload with validation

## Project Structure

```
maintrec/
├── main.py                    # FastAPI app entry point
├── seed.py                    # Demo data loader
├── run.sh                     # Server launcher script
├── config/                    # Settings, DB, templates singleton
│   ├── settings.py            # App configuration
│   ├── db.py                  # SQLAlchemy engine + session
│   └── templates.py           # Shared Jinja2Templates instance
├── models/                    # ORM models (8 entities)
│   ├── site.py                # Sites (locations/farms)
│   ├── manufacturer.py        # Manufacturers (Vestas, etc.)
│   ├── asset_type.py          # Asset types (wind_turbine, solar_inverter, battery_rack)
│   ├── asset.py               # Individual assets
│   ├── case_model.py          # Maintenance cases
│   ├── symptom.py             # Symptoms per case
│   ├── resolution.py          # Resolution records
│   └── knowledge_rule.py      # IF/THEN rules for predictive advice
├── routes/                    # FastAPI route modules (6 routers)
│   ├── dashboard.py           # Dashboard stats API
│   ├── sites.py               # Site CRUD
│   ├── assets.py              # Asset CRUD + search
│   ├── cases.py               # Case CRUD + pattern matching
│   ├── knowledge.py           # Knowledge base rules CRUD
│   └── import_export.py       # CSV import/export
├── services/                  # Business logic
│   ├── pattern_matching.py    # Jaccard similarity + rule scoring
│   ├── csv_import.py          # CSV parser with validation
│   └── report_generator.py    # Dashboard stats + case reports (text)
├── static/                    # Static assets
│   ├── css/main.css           # Responsive CSS framework
│   └── js/main.js             # Client-side helpers
├── templates/                 # Jinja2 HTML templates (16 pages)
│   ├── base.html              # Master layout with sidebar nav
│   ├── dashboard.html         # Dashboard overview + stats cards
│   ├── cases.html / case_new.html / case_detail.html / case_report.html
│   ├── assets.html / asset_new.html / asset_detail.html
│   ├── sites.html / site_new.html / site_detail.html
│   ├── knowledge.html / knowledge_new.html / knowledge_edit.html
│   └── import.html            # CSV upload page
└── data/                      # (Generated DB, CSV templates)
```

## Features (Phase 1 - Complete)

- Site management with location tracking
- Cross-manufacturer asset registry (Wind/Solar/Battery)
- Full case lifecycle: Create -> Diagnose -> Resolve -> Close
- Symptom tracking with severity levels
- Pattern matching engine (symptom-based historical search + Jaccard similarity)
- Knowledge base with IF/THEN diagnostic rules
- Auto-generated troubleshooting reports (text)
- CSV import for bulk data ingestion
- Responsive UI optimized for field tablets and laptops

## Seeded Demo Data

4 sites across 3 asset types:
- **North Sea Alpha** — Vestas V150 wind turbines
- **Cedar Ridge Wind Farm** — GE Haliade-X, Siemens SG turbine
- **Solaris Desert Array** — SolarEdge inverters, REC panels
- **Green Valley Battery Park** — Tesla Megapack racks

8 maintenance cases covering gearbox faults, generator overheating, inverter issues, and BMS imbalances. 8 knowledge rules with auto-triggering diagnostics.

## Upcoming Phases

- **Phase 2**: SCADA/MQTT connectors for automated data ingestion
- **Phase 3**: ML-based failure prediction (training on accumulated case data)
- **Phase 4**: Multi-site sync/replication hub
- **Phase 5**: PDF report generation + export integrations
