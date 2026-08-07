import streamlit as st
import duckdb
import pandas as pd
import altair as alt

# 1. Page Cnofiguration
st.set_page_config(page_title="Stockholm Accessibility", layout="wide")

st.title("🚇 Stockholm Accessibility Dashboard")
# st.write("Hello World! The Streamlit app is up and running successfully.")

# 2. Connect to DuckDB (cached)
@st.cache_resource
def get_duckdb_connection():
    return duckdb.connect("stockholm.duckdb", read_only=True)

try:
    conn = get_duckdb_connection()
    st.success("Connected to DuckDB successfully!")
except Exception as e:
    # Stop here so the rest of the app never runs against an undefined connection.
    # A common cause is another process (e.g. the notebook) holding a write lock on the file.
    st.error(f"Failed to connect to DuckDB: {e}")
    st.stop()

@st.cache_data
def run_streamlit_query(query):
    return conn.execute(query).fetchdf()


def feed_in(months, col="feed_version"):
    """Build a `col IN (DATE '...', ...)` predicate from a list of 'YYYY-MM-DD' month strings."""
    values = ", ".join(f"DATE '{m}'" for m in months)
    return f"{col} IN ({values})"


# Coordinates live only in `stops`; station-level views key on station_id, so we map
# station_id -> averaged lat/lon via route_stops (100% coverage).
def station_coords():
    """One representative lat/lon per station_id, averaged across its stops."""
    return run_streamlit_query("""
        SELECT rs.station_id,
               AVG(s.stop_lat) AS lat,
               AVG(s.stop_lon) AS lon
        FROM route_stops rs
        JOIN stops s
          ON rs.stop_id = s.stop_id AND rs.feed_version = s.feed_version
        GROUP BY rs.station_id
    """)


def scaled_size(series, lo=25, hi=180):
    """Map a numeric series to marker radii (metres) for st.map."""
    top = series.max()
    if not top or pd.isna(top):
        return lo
    return lo + (series / top) * (hi - lo)


def map_legend(mapping):
    """Render a small colored-square legend under a map."""
    items = " &nbsp;&nbsp; ".join(
        f"<span style='color:{c}; font-size:1.1em'>\u25a0</span> {label}"
        for label, c in mapping.items()
    )
    st.markdown(items, unsafe_allow_html=True)


MODE_COLORS = {"Train": "#1f77b4", "Metro": "#d62728", "Bus": "#ff7f0e",
               "Tram": "#2ca02c", "Ferry": "#17becf"}
ACCESS_COLORS = {"High": "#d62728", "Medium": "#ff7f0e", "Low": "#1f77b4"}
SEASON_COLORS = {"Winter": "#1f77b4", "Spring": "#2ca02c",
                 "Summer": "#d62728", "Autumn": "#ff7f0e"}

SEASON_OPTIONS = ["All", "Winter", "Spring", "Summer", "Autumn"]
SEASON_MONTHS = {"Winter": (12, 1, 2), "Spring": (3, 4, 5),
                 "Summer": (6, 7, 8), "Autumn": (9, 10, 11)}


def season_predicate(season, col="feed_version"):
    """SQL predicate selecting feeds whose month falls in the given season."""
    mm = ", ".join(str(m) for m in SEASON_MONTHS[season])
    return f"extract(month from {col}) IN ({mm})"

# CREATE TABS ELEMENTS
tab1, tab2, tab3, tab4, tab5 = st.tabs(["Data Explorer", "Network Overview", "Service Availability", "Accessibility Analysis", "Seasonal Analysis"])

def sidebars(key="default"):
    with st.container(border=True):
            # 1. Season selection comes first
            selected_season = st.selectbox("Season", ["All", "Winter", "Spring", "Summer", "Autumn"], key=f"season_{key}")
    
            # 2. SQL to extract month digits and assign a season string on the fly.
            # This regex looks for any two-digit number (\d{2}) inside your feed_version string.
            # Adjust the regex position or substring mapping depending on your exact text structure.
            base_query = """
                WITH processed_feeds AS (
                    SELECT 
                        feed_version,
                        -- Extract the two-digit month string from feed_version
                        extract(month from feed_version) AS month_str
                    FROM feed_info
                ),
                categorized_feeds AS (
                    SELECT 
                        feed_version,
                        CASE 
                            WHEN month_str IN (6, 7, 8) THEN 'Summer'
                            WHEN month_str IN (9, 10, 11) THEN 'Autumn'
                            WHEN month_str IN (12, 1, 2) THEN 'Winter'
                            WHEN month_str IN (3, 4, 5) THEN 'Spring'
                            ELSE 'Unknown'
                        END AS calculated_season
                    FROM processed_feeds
                )
                SELECT DISTINCT feed_version 
                FROM categorized_feeds
            """
    
            # 3. Dynamic Filter Logic (season values come from a fixed list, so interpolation is safe)
            if selected_season == "All":
                final_query = f"{base_query} ORDER BY feed_version"
            else:
                final_query = f"{base_query} WHERE calculated_season = '{selected_season}' ORDER BY feed_version"

            months_df = run_streamlit_query(final_query)

            # 4. Candidate months for the chosen season (all 12 when season is "All")
            if months_df is not None and not months_df.empty:
                candidate_months = [pd.Timestamp(m).strftime("%Y-%m-%d") for m in months_df["feed_version"].tolist()]
            else:
                candidate_months = []

            # 5. Month is optional: "All" uses every month in the season scope; picking a
            #    specific month narrows down to just that one.
            if candidate_months:
                selected_month = st.selectbox(
                    "Month", ["All"] + candidate_months, index=0, key=f"month_{key}"
                )
                months = candidate_months if selected_month == "All" else [selected_month]
            else:
                st.warning(f"No feed versions found for {selected_season} in the database records.")
                selected_month = None
                months = []
    return selected_season, selected_month, months

with tab1:
    st.header("Database Metadata & Inspection")
    st.subheader("📋 Available Tables in Database")

    try:
        # Query DuckDB system tables to see what data you have
        tables_df = run_streamlit_query("SHOW TABLES;")
        
        if not tables_df.empty:
            st.dataframe(tables_df)
            
            # Convert the table column from the dataframe into a clean Python list
            all_tables = tables_df.iloc[:, 0].tolist()
            
            st.write("---")
            st.subheader("🔍 Dynamic Table Explorer")
            
            # 2. Build the dropdown widget. 
            # By setting index=0, 'agency' (or whichever table is first) is selected by default!
            selected_table = st.selectbox(
                label="Choose a table or view to preview:",
                options=all_tables,
                index=0,
            )
            
            # 3. Dynamic Preview Execution
            st.write(f"Previewing first 5 rows of `{selected_table}`:")
            
            # Streamlit injects the chosen variable directly into the SQL string
            preview_df = run_streamlit_query(f"SELECT * FROM {selected_table} LIMIT 5;")
            st.dataframe(preview_df, use_container_width=True)
            
            # 4. Optional: Quick row counter metric for the selected table
            count_df = run_streamlit_query(f"SELECT COUNT(*) as total FROM {selected_table};")
            total_rows = count_df.iloc[0, 0]
            st.metric(label=f"Total Rows in {selected_table}", value=f"{total_rows:,}")
        else:
            st.warning("Connected, but no tables or views were found in this database file.")
            
    except Exception as e:
        st.error(f"Error executing explorer loop: {e}")

    st.write("---")
    st.subheader("\U0001f5fa\ufe0f All Stop Locations")
    map_season = st.selectbox("Season", SEASON_OPTIONS, key="map_season_tab1")
    season_clause = "" if map_season == "All" else f"AND {season_predicate(map_season)}"
    stops_geo = run_streamlit_query(f"""
        SELECT DISTINCT stop_lat AS lat, stop_lon AS lon
        FROM stops
        WHERE stop_lat IS NOT NULL AND stop_lon IS NOT NULL
        {season_clause}
    """)
    st.map(stops_geo, size=20)

with tab2:
    st.subheader("Network Overview")
    st.write("Size and structure of the network for the selected scope, with year-round context.")

    selected_season, selected_month, months = sidebars(key="tab2")

    # transport_mode mapping reused across queries (route_transport view is not available read-only)
    TRANSPORT_MODE_CASE = """
        CASE route_type
            WHEN 100 THEN 'Train'
            WHEN 401 THEN 'Metro'
            WHEN 700 THEN 'Bus'
            WHEN 900 THEN 'Tram'
            WHEN 1000 THEN 'Ferry'
            ELSE COALESCE(route_desc, 'Other')
        END AS transport_mode
    """

    if not months:
        st.info("No month available for the chosen season.")
    else:
        # Routes/stops/agencies are counted as distinct IDs (network size, ~stable across
        # months); trips/transfers are summed across the scope (schedule volume grows with months).
        kpi = run_streamlit_query(f"""
            SELECT
                (SELECT COUNT(DISTINCT agency_id) FROM agency    WHERE {feed_in(months)}) AS agencies,
                (SELECT COUNT(DISTINCT route_id)  FROM routes     WHERE {feed_in(months)}) AS routes,
                (SELECT COUNT(*)                  FROM trips      WHERE {feed_in(months)}) AS trips,
                (SELECT COUNT(DISTINCT stop_id)   FROM stops      WHERE {feed_in(months)}) AS stops,
                (SELECT COUNT(*)                  FROM transfers  WHERE {feed_in(months)}) AS transfers
        """)

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Agencies", f"{int(kpi['agencies'][0]):,}")
        c2.metric("Routes", f"{int(kpi['routes'][0]):,}")
        c3.metric("Trips", f"{int(kpi['trips'][0]):,}")
        c4.metric("Stops", f"{int(kpi['stops'][0]):,}")
        c5.metric("Transfers", f"{int(kpi['transfers'][0]):,}")

        st.write("---")

        # 2. Composition charts: routes by transport mode and by operator
        left, right = st.columns(2)

        with left:
            st.markdown("**Routes by Transport Mode**")
            by_mode = run_streamlit_query(f"""
                WITH route_transport AS (
                    SELECT route_id, {TRANSPORT_MODE_CASE}
                    FROM routes
                    WHERE {feed_in(months)}
                )
                SELECT transport_mode as 'Transport mode', COUNT(DISTINCT route_id) AS routes
                FROM route_transport
                GROUP BY transport_mode
                ORDER BY routes DESC
            """)
            st.bar_chart(by_mode, x="Transport mode", y="routes", horizontal=True)

        with right:
            st.markdown("**Top Operators by Routes**")
            by_operator = run_streamlit_query(f"""
                SELECT a.agency_name as Agency, COUNT(DISTINCT r.route_id) AS routes
                FROM agency a
                JOIN routes r
                  ON a.agency_id = r.agency_id AND a.feed_version = r.feed_version
                WHERE {feed_in(months, 'a.feed_version')}
                GROUP BY a.agency_name
                ORDER BY routes DESC
                LIMIT 10
            """)
            st.bar_chart(by_operator, x="Agency", y="routes", horizontal=True)

        st.write("---")

        # 3. Network size trend across all months (context for the single-month KPIs)
        st.markdown("**Network Size Across Months**")
        trend = run_streamlit_query("""
            SELECT
                f.feed_version,
                (SELECT COUNT(DISTINCT route_id) FROM routes WHERE feed_version = f.feed_version) AS routes,
                (SELECT COUNT(DISTINCT trip_id)  FROM trips  WHERE feed_version = f.feed_version) AS trips,
                (SELECT COUNT(DISTINCT stop_id)  FROM stops  WHERE feed_version = f.feed_version) AS stops
            FROM feed_info f
            ORDER BY f.feed_version
        """)
        metric_choice = st.radio(
            "Metric", ["routes", "trips", "stops"], horizontal=True, key="trend_metric_tab2"
        )
        c1, c2 = st.tabs(["Chart", "Dataframe"])
        c1.line_chart(trend, x="feed_version", y=metric_choice)
        c2.dataframe(trend, use_container_width=True)

        st.write("---")

        # Geographic view: each station colored by its dominant transport mode
        st.markdown("**Stop Locations by Transport Mode**")
        geo_mode = run_streamlit_query(f"""
            WITH ranked AS (
                SELECT station_id, transport_mode,
                       ROW_NUMBER() OVER (PARTITION BY station_id
                                          ORDER BY COUNT(*) DESC) AS rn
                FROM route_stops
                WHERE {feed_in(months)}
                GROUP BY station_id, transport_mode
            )
            SELECT station_id, transport_mode FROM ranked WHERE rn = 1
        """)
        geo = geo_mode.merge(station_coords(), on="station_id")
        geo["color"] = geo["transport_mode"].map(MODE_COLORS).fillna("#888888")
        st.map(geo, latitude="lat", longitude="lon", color="color", size=40)
        map_legend(MODE_COLORS)


with tab3:
    st.subheader("Service Availability")
    st.write("Scheduled service levels for the selected scope, by route, mode and time of day.")

    selected_season, selected_month, months = sidebars(key="tab3")

    if not months:
        st.info("No month available for the chosen season.")
    else:
        # 1. KPI row: total trips, weekday/weekend averages, busiest hour
        totals = run_streamlit_query(f"""
            SELECT COUNT(*) AS trips
            FROM trips WHERE {feed_in(months)}
        """)
        week_avgs = run_streamlit_query(f"""
            WITH daily AS (
                SELECT cd.date,
                    CASE WHEN weekday(cd.date) IN (0, 6) THEN 'Weekend' ELSE 'Weekday' END AS week_type,
                    COUNT(DISTINCT t.trip_id) AS trip_count
                FROM calendar_dates cd
                JOIN trips t ON cd.feed_version = t.feed_version AND cd.service_id = t.service_id
                WHERE {feed_in(months, 'cd.feed_version')}
                GROUP BY cd.date, week_type
            )
            SELECT
                ROUND(AVG(CASE WHEN week_type = 'Weekday' THEN trip_count END)) AS weekday_avg,
                ROUND(AVG(CASE WHEN week_type = 'Weekend' THEN trip_count END)) AS weekend_avg
            FROM daily
        """)
        weekday_avg = week_avgs["weekday_avg"][0]
        weekend_avg = week_avgs["weekend_avg"][0]
        peak_hour = run_streamlit_query(f"""
            SELECT departure_hour
            FROM trip_departures
            WHERE {feed_in(months)}
            GROUP BY departure_hour
            ORDER BY COUNT(DISTINCT (feed_version, trip_id)) DESC
            LIMIT 1
        """)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Total Trips", f"{int(totals['trips'][0]):,}")
        c2.metric("Avg Weekday Trips", f"{int(weekday_avg):,}" if pd.notna(weekday_avg) else "—")
        c3.metric("Avg Weekend Trips", f"{int(weekend_avg):,}" if pd.notna(weekend_avg) else "—")
        c4.metric("Busiest Hour", f"{int(peak_hour['departure_hour'][0]):02d}:00" if not peak_hour.empty else "—")

        st.write("---")

        # 2. Top routes and trips by transport mode
        left, right = st.columns(2)

        with left:
            st.markdown("**Top 10 Routes by Scheduled Trips**")
            top_routes = run_streamlit_query(f"""
                SELECT rt.transport_mode || ' ' || rt.route_short_name AS Route,
                       COUNT(DISTINCT (t.feed_version, t.trip_id)) AS trips
                FROM trips t
                JOIN route_transport rt
                  ON t.route_id = rt.route_id AND t.feed_version = rt.feed_version
                WHERE {feed_in(months, 't.feed_version')}
                GROUP BY Route
                ORDER BY trips DESC
                LIMIT 10
            """)
            st.bar_chart(top_routes, x="Route", y="trips", horizontal=True)

        with right:
            st.markdown("**Scheduled Trips by Transport Mode**")
            trips_mode = run_streamlit_query(f"""
                SELECT rt.transport_mode AS "Transport mode",
                       COUNT(DISTINCT (t.feed_version, t.trip_id)) AS trips
                FROM trips t
                JOIN route_transport rt
                  ON t.route_id = rt.route_id AND t.feed_version = rt.feed_version
                WHERE {feed_in(months, 't.feed_version')}
                GROUP BY rt.transport_mode
                ORDER BY trips DESC
            """)
            st.bar_chart(trips_mode, x="Transport mode", y="trips", horizontal=True)

        st.write("---")

        # 3. Departures across the day
        st.markdown("**Departures by Hour of Day**")
        by_hour = run_streamlit_query(f"""
            SELECT departure_hour AS "Hour", COUNT(DISTINCT (feed_version, trip_id)) AS departures
            FROM trip_departures
            WHERE {feed_in(months)}
            GROUP BY departure_hour
            ORDER BY departure_hour
        """)
        h1, h2 = st.tabs(["Chart", "Dataframe"])
        h1.line_chart(by_hour, x="Hour", y="departures")
        h2.dataframe(by_hour, use_container_width=True)

        st.write("---")

        # 4. Peak and off-peak periods
        st.markdown("**Departures by Period**")
        by_period = run_streamlit_query(f"""
            SELECT departure_period AS "Period", COUNT(DISTINCT (feed_version, trip_id)) AS departures
            FROM trip_departures
            WHERE {feed_in(months)}
            GROUP BY departure_period
            ORDER BY CASE departure_period
                WHEN 'Early Morning' THEN 1 WHEN 'Morning' THEN 2
                WHEN 'Afternoon' THEN 3 WHEN 'Evening' THEN 4
                WHEN 'Night' THEN 5 ELSE 6 END
        """)
        # st.bar_chart sorts x alphabetically, so use Altair to force chronological order.
        period_order = ["Early Morning", "Morning", "Afternoon", "Evening", "Night", "Late Night"]
        st.altair_chart(
            alt.Chart(by_period).mark_bar().encode(
                x=alt.X("Period:N", sort=period_order),
                y=alt.Y("departures:Q"),
            ),
            use_container_width=True,
        )

        st.write("---")

        # Geographic view: marker size scaled to scheduled trips at each station
        st.markdown("**Service Intensity by Location**")
        geo_service = run_streamlit_query(f"""
            SELECT station_id, COUNT(DISTINCT (feed_version, trip_id)) AS trips
            FROM route_stops
            WHERE {feed_in(months)}
            GROUP BY station_id
        """)
        geo = geo_service.merge(station_coords(), on="station_id")
        geo["size"] = scaled_size(geo["trips"])
        st.map(geo, latitude="lat", longitude="lon", size="size", color="#d62728")
        st.caption("Marker size scales with scheduled trips serving each station.")


with tab4:
    st.subheader("Accessibility Analysis")
    st.write("Passenger access to the network: routes per station, coverage and interchange hubs.")

    selected_season, selected_month, months = sidebars(key="tab4")

    # Filter route_stops to the selected month scope (a season's months, or a single month).
    season_where = f"WHERE {feed_in(months)}" if months else ""

    # 1. KPI row
    station_kpis = run_streamlit_query(f"""
        WITH s AS (
            SELECT station_id, COUNT(DISTINCT route_id) AS total_routes
            FROM route_stops {season_where}
            GROUP BY station_id
        )
        SELECT
            COUNT(*) AS stations,
            SUM(CASE WHEN total_routes >= 15 THEN 1 ELSE 0 END) AS high_access,
            ROUND(AVG(total_routes), 1) AS avg_routes
        FROM s
    """)
    hub_total = run_streamlit_query("""
        SELECT COUNT(*) AS hubs FROM station_transfers WHERE connecting_routes >= 5
    """)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Stations", f"{int(station_kpis['stations'][0]):,}")
    c2.metric("High-Access (>=15 routes)", f"{int(station_kpis['high_access'][0]):,}")
    c3.metric("Avg Routes / Station", f"{station_kpis['avg_routes'][0]:.1f}")
    c4.metric("Interchange Hubs (>=5)", f"{int(hub_total['hubs'][0]):,}")

    st.write("---")

    # 2. Busiest stations and transfer hubs
    left, right = st.columns(2)

    with left:
        st.markdown("**Top 10 Stations by Routes**")
        top_stations = run_streamlit_query(f"""
            SELECT stop_name || ' (' || substr(CAST(station_id AS VARCHAR), -8, 5) || ')' AS Station,
                   COUNT(DISTINCT route_id) AS routes
            FROM route_stops {season_where}
            GROUP BY station_id, stop_name
            ORDER BY routes DESC
            LIMIT 10
        """)
        st.bar_chart(top_stations, x="Station", y="routes", horizontal=True)

    with right:
        st.markdown("**Top 10 Interchange Hubs**")
        hubs = run_streamlit_query("""
            SELECT stop_name || ' (' || substr(CAST(station_id AS VARCHAR), -8, 5) || ')' AS Station,
                   connecting_routes
            FROM station_transfers
            ORDER BY connecting_routes DESC
            LIMIT 10
        """)
        st.bar_chart(hubs, x="Station", y="connecting_routes", horizontal=True)

    st.write("---")

    # 3. Access-level distribution and coverage by mode
    left2, right2 = st.columns(2)

    with left2:
        st.markdown("**Stations by Access Level**")
        access_levels = run_streamlit_query(f"""
            WITH s AS (
                SELECT station_id, COUNT(DISTINCT route_id) AS total_routes
                FROM route_stops {season_where}
                GROUP BY station_id
            )
            SELECT
                CASE WHEN total_routes >= 15 THEN 'High'
                     WHEN total_routes >= 5 THEN 'Medium'
                     ELSE 'Low' END AS "Access level",
                COUNT(*) AS stations
            FROM s
            GROUP BY "Access level"
            ORDER BY CASE "Access level" WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END
        """)
        st.bar_chart(access_levels, x="Access level", y="stations")

    with right2:
        st.markdown("**Median Stations per Route by Mode**")
        coverage = run_streamlit_query(f"""
            WITH rc AS (
                SELECT route_id, transport_mode, COUNT(DISTINCT station_id) AS stations
                FROM route_stops {season_where}
                GROUP BY route_id, transport_mode
            )
            SELECT transport_mode AS "Transport mode",
                   ROUND(MEDIAN(stations)) AS median_stations
            FROM rc
            GROUP BY transport_mode
            ORDER BY median_stations DESC
        """)
        st.bar_chart(coverage, x="Transport mode", y="median_stations", horizontal=True)

    st.write("---")

    # Geographic view: access level by color, routes per station by marker size
    st.markdown("**Station Accessibility Map**")
    geo_access = run_streamlit_query(f"""
        SELECT station_id, COUNT(DISTINCT route_id) AS routes
        FROM route_stops {season_where}
        GROUP BY station_id
    """)
    geo = geo_access.merge(station_coords(), on="station_id")
    geo["level"] = geo["routes"].apply(
        lambda r: "High" if r >= 15 else "Medium" if r >= 5 else "Low"
    )
    geo["color"] = geo["level"].map(ACCESS_COLORS)
    geo["size"] = scaled_size(geo["routes"])
    st.map(geo, latitude="lat", longitude="lon", color="color", size="size")
    map_legend(ACCESS_COLORS)


with tab5:
    st.subheader("Seasonal Analysis")
    st.write("How accessibility shifts across seasons and where service is consistently thin. Compares all four seasons.")

    # This tab compares seasons, so the sidebar season filter is intentionally not applied.

    # 1. KPI row
    seasonality_kpis = run_streamlit_query("""
        WITH station_season AS (
            SELECT station_id, season,
                   COUNT(DISTINCT trip_id) * 1.0 / COUNT(DISTINCT feed_version) AS dep
            FROM route_stops
            GROUP BY station_id, season
        ),
        swing AS (
            SELECT station_id, MAX(dep) AS peak_dep, MIN(dep) AS low_dep
            FROM station_season
            GROUP BY station_id
            HAVING COUNT(*) = 4
        )
        SELECT
            COUNT(*) AS year_round,
            SUM(CASE WHEN peak_dep / NULLIF(low_dep, 0) >= 2 THEN 1 ELSE 0 END) AS highly_seasonal,
            SUM(CASE WHEN peak_dep / NULLIF(low_dep, 0) < 1.25 THEN 1 ELSE 0 END) AS stable
        FROM swing
    """)
    underserved_kpi = run_streamlit_query("""
        SELECT SUM(CASE WHEN feeds_underserved = feeds_present THEN 1 ELSE 0 END) AS always_underserved
        FROM station_service
    """)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Year-Round Stations", f"{int(seasonality_kpis['year_round'][0]):,}")
    c2.metric("Highly Seasonal (>=2x)", f"{int(seasonality_kpis['highly_seasonal'][0]):,}")
    c3.metric("Stable (<1.25x)", f"{int(seasonality_kpis['stable'][0]):,}")
    c4.metric("Always Underserved", f"{int(underserved_kpi['always_underserved'][0]):,}")

    st.write("---")

    # 2. Peak season and seasonality spread
    left, right = st.columns(2)

    with left:
        st.markdown("**Stations Best Served by Season**")
        peak_season = run_streamlit_query("""
            WITH station_season AS (
                SELECT station_id, season,
                       COUNT(DISTINCT trip_id) * 1.0 / COUNT(DISTINCT feed_version) AS dep
                FROM route_stops
                GROUP BY station_id, season
            ),
            year_round AS (
                SELECT station_id FROM station_season GROUP BY station_id HAVING COUNT(*) = 4
            ),
            peak AS (
                SELECT ss.station_id, arg_max(ss.season, ss.dep) AS best_season
                FROM station_season ss
                JOIN year_round yr ON ss.station_id = yr.station_id
                GROUP BY ss.station_id
            )
            SELECT best_season AS "Season", COUNT(*) AS stations
            FROM peak
            GROUP BY best_season
            ORDER BY CASE best_season
                WHEN 'Winter' THEN 1 WHEN 'Spring' THEN 2
                WHEN 'Summer' THEN 3 ELSE 4 END
        """)
        st.bar_chart(peak_season, x="Season", y="stations")

    with right:
        st.markdown("**Station Seasonality Spread**")
        seasonality = run_streamlit_query("""
            WITH station_season AS (
                SELECT station_id, season,
                       COUNT(DISTINCT trip_id) * 1.0 / COUNT(DISTINCT feed_version) AS dep
                FROM route_stops
                GROUP BY station_id, season
            ),
            swing AS (
                SELECT station_id, MAX(dep) AS peak_dep, MIN(dep) AS low_dep
                FROM station_season
                GROUP BY station_id
                HAVING COUNT(*) = 4
            )
            SELECT
                CASE
                    WHEN peak_dep / NULLIF(low_dep, 0) >= 2 THEN 'Highly seasonal'
                    WHEN peak_dep / NULLIF(low_dep, 0) >= 1.25 THEN 'Moderately seasonal'
                    ELSE 'Stable' END AS "Seasonality",
                COUNT(*) AS stations
            FROM swing
            GROUP BY "Seasonality"
            ORDER BY CASE "Seasonality"
                WHEN 'Stable' THEN 1 WHEN 'Moderately seasonal' THEN 2 ELSE 3 END
        """)
        st.bar_chart(seasonality, x="Seasonality", y="stations")

    st.write("---")

    # 3. Underservice: persistence and by transport mode
    left2, right2 = st.columns(2)

    with left2:
        st.markdown("**Persistence of Underservice**")
        persistence = run_streamlit_query("""
            WITH flagged AS (
                SELECT station_id,
                    CASE
                        WHEN feeds_underserved = feeds_present THEN 'Always'
                        WHEN feeds_underserved > 0 THEN 'Sometimes'
                        ELSE 'Never' END AS persistence
                FROM station_service
            )
            SELECT persistence AS "Persistence", COUNT(*) AS stations
            FROM flagged
            GROUP BY persistence
            ORDER BY CASE persistence
                WHEN 'Always' THEN 1 WHEN 'Sometimes' THEN 2 ELSE 3 END
        """)
        st.bar_chart(persistence, x="Persistence", y="stations")

    with right2:
        st.markdown("**Persistently Underserved by Mode**")
        underserved_mode = run_streamlit_query("""
            WITH station_mode AS (
                SELECT station_id, transport_mode,
                       ROW_NUMBER() OVER (PARTITION BY station_id
                                          ORDER BY COUNT(DISTINCT trip_id) DESC) AS rn
                FROM route_stops
                GROUP BY station_id, transport_mode
            )
            SELECT sm.transport_mode AS "Transport mode", COUNT(*) AS stations
            FROM station_service ss
            JOIN station_mode sm ON ss.station_id = sm.station_id AND sm.rn = 1
            WHERE ss.feeds_underserved = ss.feeds_present
            GROUP BY sm.transport_mode
            ORDER BY stations DESC
        """)
        st.bar_chart(underserved_mode, x="Transport mode", y="stations", horizontal=True)

    st.write("---")

    # Geographic view: each year-round station colored by its best-served season
    st.markdown("**Peak Season by Location**")
    best_season_pick = st.selectbox("Best season", SEASON_OPTIONS, key="map_season_tab5")
    geo_season = run_streamlit_query("""
        WITH station_season AS (
            SELECT station_id, season,
                   COUNT(DISTINCT trip_id) * 1.0 / COUNT(DISTINCT feed_version) AS dep
            FROM route_stops
            GROUP BY station_id, season
        ),
        year_round AS (
            SELECT station_id FROM station_season GROUP BY station_id HAVING COUNT(*) = 4
        ),
        peak AS (
            SELECT ss.station_id, arg_max(ss.season, ss.dep) AS best_season
            FROM station_season ss
            JOIN year_round yr ON ss.station_id = yr.station_id
            GROUP BY ss.station_id
        )
        SELECT station_id, best_season FROM peak
    """)
    geo = geo_season.merge(station_coords(), on="station_id")
    if best_season_pick != "All":
        geo = geo[geo["best_season"] == best_season_pick]
    geo["color"] = geo["best_season"].map(SEASON_COLORS).fillna("#888888")
    st.map(geo, latitude="lat", longitude="lon", color="color", size=40)
    map_legend(SEASON_COLORS)