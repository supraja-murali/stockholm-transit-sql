# Stockholm Public Transport – Seasonal Accessibility Analysis

An end-to-end SQL analytics project exploring how public transport accessibility changes across seasons in Stockholm County.

Using **12 monthly GTFS static feeds** (August 2025 – July 2026) published by **SL** through the **Trafiklab KoDa API**, the project builds a DuckDB database and uses SQL to analyse how service frequency, route coverage, station accessibility and transfer connectivity vary throughout the year.

---

## Business problem

Public transport agencies aim to provide reliable and equitable access throughout the year, but scheduled services change with seasonal demand. While the physical network often remains the same, service frequency can vary considerably, affecting how accessible stations and routes are across different seasons.

This project investigates whether Stockholm's public transport accessibility remains stable throughout the year, identifies where accessibility changes the most, and highlights stations that consistently receive relatively low levels of service.

---

## Dataset

The analysis uses **12 consecutive monthly GTFS (General Transit Feed Specification) static snapshots** covering **August 2025 – July 2026**, retrieved from the **Trafiklab KoDa API**.

Each monthly feed contains scheduled public transport data including:

- Agencies
- Routes
- Trips
- Stops
- Stop times
- Service calendars
- Transfers

Every snapshot is loaded into a single DuckDB database, tagged by `feed_version`, and filtered so that only services operating during that month are included in the analysis.

The monthly GTFS feeds were downloaded from the Trafiklab KoDa API using `scripts/extract_data.py`. To reproduce the dataset, create a Trafiklab account, obtain a KoDa API key, and set it as the `KODA_API_KEY` environment variable before running the script.

---

## Project structure

```text
sql-project/
├── data/
│   └── YYYY-MM-01/
├── scripts/
│   ├── extract_data.py
│   └── load_db.py
├── stockholm_accessibility.ipynb
├── stockholm.duckdb
└── requirements.txt
```

---

## Data pipeline

The database is built in four steps:

1. **Read** – Load every monthly GTFS feed and tag records with `feed_version`.
2. **Preprocess** – Clean data, cast types and remove duplicates.
3. **Filter** – Keep only services active during each month.
4. **Load** – Insert cleaned data into typed DuckDB tables with foreign keys.

The final database contains only active scheduled services for each month while preserving the original GTFS files as the source of truth.

### Database schema

The project stores all twelve monthly feeds in one database using composite primary keys `(feed_version, …)`.

Main GTFS tables:

- `feed_info`
- `agency`
- `calendar`
- `calendar_dates`
- `routes`
- `trips`
- `stops`
- `stop_times`
- `transfers`
- `booking_rules`
- `shapes`
- `attributions`

---

## Analysis

The notebook investigates accessibility through seven analysis phases:

| Phase | Focus |
|-------|-------|
| 1 | Network overview |
| 2 | Service availability |
| 3 | Route coverage |
| 4 | Station accessibility |
| 5 | Network connectivity |
| 6 | Seasonal accessibility |
| 7 | Summary of findings |

---

## Key questions

- How does the size and structure of the network change throughout the year?
- Which transport modes and operators provide the most scheduled service?
- Which routes and stations receive the highest levels of service?
- How much does station accessibility change between seasons?
- Which stations remain consistently underserved?

---

## Key findings

- The network remains **structurally stable** throughout the year; most variation comes from **service frequency** rather than network size.
- Service frequency is highest during **summer** and lower outside the summer months.
- Station accessibility is **highly seasonal**, with most year-round stations receiving their highest service levels during summer and many experiencing more than a twofold seasonal difference.
- A small number of major stations, including **T-Centralen**, **Slussen** and **Gamla stan**, concentrate a large share of services.
- Only a small number of stations remain consistently underserved, and these are almost entirely **bus stops**.

---

## Conclusion

Stockholm's public transport network remains structurally stable throughout the year, with very little change in the number of routes and stations. What changes is the level of service. Service is highest during summer and lower outside the summer months, showing that seasonal accessibility is driven more by service frequency than by network coverage.

Seasonal differences are substantial. Nearly all year-round stations receive their highest level of service during summer, and most experience at least a twofold difference between their busiest and quietest seasons. Accessibility is also uneven across the network, with a small number of major stations—including T-Centralen, Slussen and Gamla stan—handling a large share of services, while only a small proportion of stations remain consistently underserved, almost all of which are bus stops.

Overall, Stockholm maintains broad network coverage throughout the year, but accessibility depends largely on service frequency rather than network reach. The findings highlight opportunities to review service levels at consistently underserved bus stops and at stations with the largest seasonal variations to support more consistent accessibility throughout the year.

---

## Data source

GTFS static feeds published by **SL** and retrieved through the **Trafiklab KoDa API**.

Data © Trafiklab / SL and used in accordance with Trafiklab's terms.