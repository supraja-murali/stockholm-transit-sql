from pathlib import Path
import pandas as pd
import duckdb
from pandas.tseries.offsets import MonthEnd


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = PROJECT_ROOT / "stockholm.duckdb"

TABLES = [
    "feed_info", "agency", "calendar", "stops", "booking_rules", "shapes",
    "routes", "trips", "stop_times", "calendar_dates", "transfers", "attributions",
]

def create_db(db_path):
    conn = duckdb.connect(db_path)
    conn.execute("""
    DROP TABLE IF EXISTS stop_times CASCADE;
    DROP TABLE IF EXISTS attributions CASCADE;
    DROP TABLE IF EXISTS transfers CASCADE;
    DROP TABLE IF EXISTS calendar_dates CASCADE;
    DROP TABLE IF EXISTS trips CASCADE;
    DROP TABLE IF EXISTS routes CASCADE;
    DROP TABLE IF EXISTS agency CASCADE;
    DROP TABLE IF EXISTS calendar CASCADE;
    DROP TABLE IF EXISTS stops CASCADE;
    DROP TABLE IF EXISTS booking_rules CASCADE;
    DROP TABLE IF EXISTS shapes CASCADE;
    DROP TABLE IF EXISTS feed_info CASCADE;
    """)
    
    # =========================================================
    # CREATE TABLES FROM CLEANED PIPELINE
    # =========================================================

    conn.execute("""
    -- =========================================================
    -- PARENT TABLES (No foreign key dependencies)
    -- =========================================================

    CREATE TABLE agency (
        feed_version DATE,
        agency_id VARCHAR,
        agency_name VARCHAR,
        agency_url VARCHAR,
        agency_timezone VARCHAR,
        agency_lang VARCHAR,
        agency_fare_url VARCHAR,
        
        PRIMARY KEY (feed_version, agency_id)
    );

    CREATE TABLE calendar (
        feed_version DATE,
        service_id VARCHAR,
        monday INTEGER,
        tuesday INTEGER,
        wednesday INTEGER,
        thursday INTEGER,
        friday INTEGER,
        saturday INTEGER,
        sunday INTEGER,
        start_date DATE,
        end_date DATE,
                 
        PRIMARY KEY(feed_version, service_id)
    );

    CREATE TABLE stops (
        feed_version DATE,
        stop_id VARCHAR,
        stop_name VARCHAR,
        stop_lat DOUBLE,
        stop_lon DOUBLE,
        location_type INTEGER,
        parent_station VARCHAR,
        platform_code VARCHAR,
        
        PRIMARY KEY (feed_version, stop_id)
    );

    CREATE TABLE booking_rules (
        feed_version DATE,
        booking_rule_id VARCHAR,
        booking_type INTEGER,
        prior_notice_duration_min INTEGER,
        prior_notice_last_day VARCHAR,
        prior_notice_last_time VARCHAR,
        message VARCHAR,
        phone_number VARCHAR,
                 
        PRIMARY KEY (feed_version, booking_rule_id)
    );

    CREATE TABLE shapes (
        feed_version DATE,
        shape_id VARCHAR,
        shape_pt_lat DOUBLE,
        shape_pt_lon DOUBLE,
        shape_pt_sequence INTEGER,
        shape_dist_traveled DOUBLE,
                 
        PRIMARY KEY (feed_version, shape_id, shape_pt_sequence)
    );

    -- =========================================================
    -- CHILD TABLES (Depend on parent tables)
    -- =========================================================

    CREATE TABLE routes (
        feed_version DATE,
        route_id VARCHAR,
        agency_id VARCHAR,
        route_short_name VARCHAR,
        route_long_name VARCHAR,
        route_type INTEGER,
        route_desc VARCHAR,
        
        PRIMARY KEY (feed_version, route_id),
        FOREIGN KEY (feed_version, agency_id) REFERENCES agency(feed_version, agency_id)
    );

    CREATE TABLE trips (
        feed_version DATE,
        route_id VARCHAR,
        service_id VARCHAR,
        trip_id VARCHAR,
        trip_headsign VARCHAR,
        trip_short_name VARCHAR,
        direction_id INTEGER,
        shape_id VARCHAR,
        samtrafiken_internal_trip_number VARCHAR,
    
        PRIMARY KEY (feed_version, trip_id),         
        FOREIGN KEY (feed_version, route_id) REFERENCES routes(feed_version, route_id),
        FOREIGN KEY (feed_version, service_id) REFERENCES calendar(feed_version, service_id)
    );

    CREATE TABLE stop_times (
        feed_version DATE,
        trip_id VARCHAR,
        arrival_time VARCHAR,
        departure_time VARCHAR,
        stop_id VARCHAR,
        stop_sequence INTEGER,
        stop_headsign VARCHAR,
        pickup_type INTEGER,
        drop_off_type INTEGER,
        shape_dist_traveled DOUBLE,
        timepoint INTEGER,
        pickup_booking_rule_id VARCHAR,
        drop_off_booking_rule_id VARCHAR,
        
        PRIMARY KEY (feed_version, trip_id, stop_sequence),
        FOREIGN KEY (feed_version, trip_id) REFERENCES trips(feed_version, trip_id),
        FOREIGN KEY (feed_version, stop_id) REFERENCES stops(feed_version, stop_id),
        FOREIGN KEY (feed_version, pickup_booking_rule_id) REFERENCES booking_rules(feed_version, booking_rule_id),
        FOREIGN KEY (feed_version, drop_off_booking_rule_id) REFERENCES booking_rules(feed_version, booking_rule_id)
    );

    CREATE TABLE calendar_dates (
        feed_version DATE,
        service_id VARCHAR,
        date DATE,
        exception_type INTEGER,
        PRIMARY KEY (feed_version, service_id, date),
        FOREIGN KEY (feed_version, service_id) REFERENCES calendar(feed_version, service_id)
    );

    CREATE TABLE transfers (
        feed_version DATE,
        from_stop_id VARCHAR,
        to_stop_id VARCHAR,
        transfer_type INTEGER,
        min_transfer_time INTEGER,
        from_trip_id VARCHAR,
        to_trip_id VARCHAR,
        FOREIGN KEY (feed_version, from_stop_id) REFERENCES stops(feed_version, stop_id),
        FOREIGN KEY (feed_version, to_stop_id) REFERENCES stops(feed_version, stop_id),
        FOREIGN KEY (feed_version, from_trip_id) REFERENCES trips(feed_version, trip_id),
        FOREIGN KEY (feed_version, to_trip_id) REFERENCES trips(feed_version, trip_id)
    );

    CREATE TABLE attributions (
        feed_version DATE,
        trip_id VARCHAR,
        organization_name VARCHAR,
        is_operator INTEGER,
        FOREIGN KEY (feed_version, trip_id) REFERENCES trips(feed_version, trip_id)
    );

    CREATE TABLE feed_info (
        feed_version DATE,
        feed_id VARCHAR,
        feed_publisher_name VARCHAR,
        feed_publisher_url VARCHAR,
        feed_lang VARCHAR
    );
    """)

    print("✅ All tables created")

    conn.close()

def load_df_to_db(conn, gtfs):
    for name, df in gtfs.items():
        if df.empty:
            print(f"{name} is empty, skipping")
            continue
        print(f"Loading {name}...")
        conn.register("tmp_df", df)
        cols = ", ".join(df.columns)
        conn.execute(f"""
            INSERT INTO {name} ({cols})
            SELECT {cols}
            FROM tmp_df
        """)
        conn.unregister("tmp_df")
        print(f"  {len(df)} rows loaded into {name}")

def preprocess_data(gtfs):
    # preprocess every table
    numeric_columns = {
        "route_type",
        "direction_id",
        "stop_sequence",
        "pickup_type",
        "drop_off_type",
        "shape_dist_traveled",
        "timepoint",
        "exception_type",
        "min_transfer_time",
        "transfer_type",
        "location_type",
        "booking_type",
        "prior_notice_duration_min",
        "is_operator",
        "shape_pt_lat",
        "shape_pt_lon",
        "shape_pt_sequence",
        "stop_lat",
        "stop_lon",
    }

    date_columns = {
        "start_date",
        "end_date",
        "date",
    }

    for table_name, df in gtfs.items():

        print(f"    Preprocessing {table_name}...")

        # -------------------------------------------------
        # feed_version
        # -------------------------------------------------
        if "feed_version" in df.columns:
            df["feed_version"] = pd.to_datetime(
                df["feed_version"],
                errors="coerce"
            )

        # -------------------------------------------------
        # Trim whitespace from all string columns
        # -------------------------------------------------
        string_cols = df.select_dtypes(include="object").columns

        for col in string_cols:
            df[col] = df[col].str.strip()

        # -------------------------------------------------
        # Replace empty strings with NULL
        # -------------------------------------------------
        df.replace("", pd.NA, inplace=True)

        # -------------------------------------------------
        # Convert GTFS date columns
        # -------------------------------------------------
        for col in date_columns:
            if col in df.columns:
                df[col] = pd.to_datetime(
                    df[col],
                    format="%Y%m%d",
                    errors="coerce"
                )

        # -------------------------------------------------
        # Convert numeric columns
        # -------------------------------------------------
        for col in numeric_columns:
            if col in df.columns:
                df[col] = pd.to_numeric(
                    df[col],
                    errors="coerce"
                )

        # -------------------------------------------------
        # Remove exact duplicate rows
        # -------------------------------------------------
        df.drop_duplicates(inplace=True)

        # -------------------------------------------------
        # Reset index
        # -------------------------------------------------
        df.reset_index(drop=True, inplace=True)

        gtfs[table_name] = df

    return gtfs

def filter_data(gtfs):
    """
    Filter one monthly GTFS snapshot.

    - Keep only services active during the feed month.
    - Trim service validity to the month.
    - Cascade filtering to dependent tables.
    """

    # ======================================================
    # Month boundaries
    # ======================================================

    month_start = gtfs["calendar"]["feed_version"].iloc[0]
    month_end = month_start + MonthEnd(0)

    # ======================================================
    # Calendar
    # ======================================================

    calendar = gtfs["calendar"]

    calendar = calendar[
        (calendar["start_date"] <= month_end) &
        (calendar["end_date"] >= month_start)
    ].copy()

    # Trim dates to this month

    calendar["start_date"] = calendar["start_date"].clip(lower=month_start)
    calendar["end_date"] = calendar["end_date"].clip(upper=month_end)

    gtfs["calendar"] = calendar

    valid_services = set(calendar["service_id"])

    # ======================================================
    # Calendar dates
    # ======================================================

    if "calendar_dates" in gtfs:

        calendar_dates = gtfs["calendar_dates"]

        calendar_dates = calendar_dates[
            calendar_dates["service_id"].isin(valid_services)
        ].copy()

        calendar_dates = calendar_dates[
            (calendar_dates["date"] >= month_start) &
            (calendar_dates["date"] <= month_end)
        ]

        gtfs["calendar_dates"] = calendar_dates

    # ======================================================
    # Trips
    # ======================================================

    trips = gtfs["trips"]

    trips = trips[
        trips["service_id"].isin(valid_services)
    ].copy()

    gtfs["trips"] = trips

    valid_trip_ids = set(trips["trip_id"])
    valid_route_ids = set(trips["route_id"])
    valid_shape_ids = set(trips["shape_id"].dropna())

    # ======================================================
    # Stop times
    # ======================================================

    stop_times = gtfs["stop_times"]

    stop_times = stop_times[
        stop_times["trip_id"].isin(valid_trip_ids)
    ].copy()

    gtfs["stop_times"] = stop_times

    valid_stop_ids = set(stop_times["stop_id"])

    booking_rule_ids = (
        set(stop_times["pickup_booking_rule_id"].dropna()) |
        set(stop_times["drop_off_booking_rule_id"].dropna())
    )

    # ======================================================
    # Routes
    # ======================================================

    routes = gtfs["routes"]

    routes = routes[
        routes["route_id"].isin(valid_route_ids)
    ].copy()

    gtfs["routes"] = routes

    valid_agency_ids = set(routes["agency_id"])

    # ======================================================
    # Agency
    # ======================================================

    agency = gtfs["agency"]

    agency = agency[
        agency["agency_id"].isin(valid_agency_ids)
    ].copy()

    gtfs["agency"] = agency

    # ======================================================
    # Shapes
    # ======================================================

    shapes = gtfs["shapes"]

    shapes = shapes[
        shapes["shape_id"].isin(valid_shape_ids)
    ].copy()

    gtfs["shapes"] = shapes

    # ======================================================
    # Booking rules
    # ======================================================

    booking_rules = gtfs["booking_rules"]

    booking_rules = booking_rules[
        booking_rules["booking_rule_id"].isin(booking_rule_ids)
    ].copy()

    gtfs["booking_rules"] = booking_rules

    # ======================================================
    # Stops
    # ======================================================

    stops = gtfs["stops"]

    parent_stations = set(
        stops.loc[
            stops["stop_id"].isin(valid_stop_ids),
            "parent_station"
        ].dropna()
    )

    keep_stop_ids = valid_stop_ids | parent_stations

    stops = stops[
        stops["stop_id"].isin(keep_stop_ids)
    ].copy()

    gtfs["stops"] = stops

    valid_stop_ids = set(stops["stop_id"])

    # ======================================================
    # Transfers
    # ======================================================

    transfers = gtfs["transfers"]

    transfers = transfers[
        transfers["from_stop_id"].isin(valid_stop_ids) &
        transfers["to_stop_id"].isin(valid_stop_ids)
    ].copy()

    if "from_trip_id" in transfers.columns:
        transfers = transfers[
            transfers["from_trip_id"].isna() |
            transfers["from_trip_id"].isin(valid_trip_ids)
        ]

    if "to_trip_id" in transfers.columns:
        transfers = transfers[
            transfers["to_trip_id"].isna() |
            transfers["to_trip_id"].isin(valid_trip_ids)
        ]

    gtfs["transfers"] = transfers

    # ======================================================
    # Attributions
    # ======================================================

    attributions = gtfs["attributions"]

    attributions = attributions[
        attributions["trip_id"].isin(valid_trip_ids)
    ].copy()

    gtfs["attributions"] = attributions

    return gtfs


def load_db(data_dir, conn):
    for folder in sorted(data_dir.iterdir()):
        gtfs={}
        if folder.is_dir():
            print(f"Reading {folder.name}...")
            for table in TABLES:
                file_path = folder / f"{table}.txt"
                if not file_path.exists():
                    print(f"  ⚠ {table}.txt not found")
                    continue
                print(f"    Reading {table}.txt")
                df = pd.read_csv(
                    file_path,
                    dtype=str,
                    low_memory=False
                )
                # Tag every row with the monthly feed version
                df["feed_version"] = pd.to_datetime(folder.name)
                cols = ["feed_version"] + [c for c in df.columns if c != "feed_version"]
                df = df[cols]
                gtfs[table] = df
        print(f"Preprocessing {folder.name}...")
        gtfs = preprocess_data(gtfs)
        print(f"Filtering {folder.name}...")
        gtfs = filter_data(gtfs)
        if gtfs is not None:
            print(f"Loading {folder.name} into database...")
            load_df_to_db(conn, gtfs)