"""Generate a synthetic telecom database (SQLite). Run: python -m telecomsql.generate

Everything here is random but seeded, so the same seed always gives the same data.
No real subscribers, numbers or locations are used.
"""
import argparse
import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE plans (
    plan_id        TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    type           TEXT NOT NULL CHECK (type IN ('prepaid', 'postpaid')),
    monthly_fee    REAL NOT NULL,      -- PKR
    data_gb        INTEGER NOT NULL,   -- included data per month
    voice_minutes  INTEGER NOT NULL    -- included on-net minutes per month
);
CREATE TABLE cell_sites (
    site_id   TEXT PRIMARY KEY,
    city      TEXT NOT NULL,
    region    TEXT NOT NULL,
    tech      TEXT NOT NULL CHECK (tech IN ('3G', '4G', '5G'))
);
CREATE TABLE subscribers (
    subscriber_id  TEXT PRIMARY KEY,
    msisdn         TEXT NOT NULL,      -- fake number
    plan_id        TEXT NOT NULL REFERENCES plans(plan_id),
    home_city      TEXT NOT NULL,
    activation_date TEXT NOT NULL,     -- YYYY-MM-DD
    status         TEXT NOT NULL CHECK (status IN ('active', 'suspended', 'churned'))
);
CREATE TABLE cdrs (
    cdr_id         INTEGER PRIMARY KEY,
    subscriber_id  TEXT NOT NULL REFERENCES subscribers(subscriber_id),
    site_id        TEXT NOT NULL REFERENCES cell_sites(site_id),
    event_type     TEXT NOT NULL CHECK (event_type IN ('voice', 'sms', 'data')),
    start_time     TEXT NOT NULL,      -- YYYY-MM-DD HH:MM:SS
    duration_sec   INTEGER NOT NULL,   -- voice only, 0 for sms/data
    data_mb        REAL NOT NULL,      -- data only, 0 for voice/sms
    call_result    TEXT NOT NULL CHECK (call_result IN ('completed', 'dropped', 'failed', 'n/a')),
    charge_pkr     REAL NOT NULL       -- out-of-bundle charge
);
CREATE INDEX cdrs_time ON cdrs(start_time);
CREATE INDEX cdrs_sub ON cdrs(subscriber_id);
CREATE INDEX cdrs_site ON cdrs(site_id);
"""

PLANS = [
    ("P-PRE-S", "Starter Prepaid", "prepaid", 499, 5, 300),
    ("P-PRE-M", "Smart Prepaid", "prepaid", 999, 15, 1000),
    ("P-POST-M", "Business Postpaid", "postpaid", 2499, 40, 3000),
    ("P-POST-L", "Unlimited Postpaid", "postpaid", 4999, 120, 10000),
]
CITIES = {
    "Karachi": "Sindh", "Hyderabad": "Sindh", "Lahore": "Punjab", "Faisalabad": "Punjab",
    "Multan": "Punjab", "Islamabad": "Capital", "Peshawar": "Khyber Pakhtunkhwa", "Quetta": "Balochistan",
}
# Some sites are deliberately worse, so drop-rate questions have a real answer.
BAD_SITES = {"KHI-007", "LHE-004", "PEW-002"}


def generate(path: str, seed: int = 42, subscribers: int = 2000, days: int = 30, start: str = "2026-11-01") -> dict:
    rng = random.Random(seed)
    Path(path).unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    conn.executemany("INSERT INTO plans VALUES (?,?,?,?,?,?)", PLANS)

    sites = []
    for city, region in CITIES.items():
        code = {"Karachi": "KHI", "Hyderabad": "HYD", "Lahore": "LHE", "Faisalabad": "FSD", "Multan": "MUX",
                "Islamabad": "ISB", "Peshawar": "PEW", "Quetta": "UET"}[city]
        n = 10 if city in ("Karachi", "Lahore") else 5
        for i in range(1, n + 1):
            tech = rng.choices(["3G", "4G", "5G"], weights=[2, 6, 2])[0]
            sites.append((f"{code}-{i:03d}", city, region, tech))
    conn.executemany("INSERT INTO cell_sites VALUES (?,?,?,?)", sites)
    sites_by_city: dict[str, list[str]] = {}
    for s in sites:
        sites_by_city.setdefault(s[1], []).append(s[0])

    subs = []
    city_weights = [30, 5, 25, 8, 6, 12, 8, 6]
    for i in range(1, subscribers + 1):
        plan = rng.choices(PLANS, weights=[40, 35, 15, 10])[0][0]
        city = rng.choices(list(CITIES), weights=city_weights)[0]
        act = datetime(2022, 1, 1) + timedelta(days=rng.randint(0, 1700))
        status = rng.choices(["active", "suspended", "churned"], weights=[88, 4, 8])[0]
        subs.append((f"S{i:05d}", f"+92-300-{rng.randint(1000000, 9999999)}", plan, city, act.strftime("%Y-%m-%d"), status))
    conn.executemany("INSERT INTO subscribers VALUES (?,?,?,?,?,?)", subs)

    t0 = datetime.fromisoformat(start)
    rows = []
    for sub_id, _, plan, city, _, status in subs:
        activity = {"P-PRE-S": 3, "P-PRE-M": 5, "P-POST-M": 8, "P-POST-L": 10}[plan]
        if status == "churned":
            activity = 1
        for _ in range(rng.randint(activity * days // 3, activity * days // 2 + 1)):
            # 85% of traffic on home-city sites, the rest while travelling
            site_city = city if rng.random() < 0.85 else rng.choice(list(CITIES))
            site = rng.choice(sites_by_city[site_city])
            ts = t0 + timedelta(seconds=rng.randint(0, days * 86400 - 1))
            # evening peak: move some events to 18:00-23:00
            if rng.random() < 0.3:
                ts = ts.replace(hour=rng.randint(18, 22))
            event = rng.choices(["voice", "sms", "data"], weights=[45, 15, 40])[0]
            dur, mb, result, charge = 0, 0.0, "n/a", 0.0
            if event == "voice":
                dur = int(rng.expovariate(1 / 150)) + 5
                drop_p = 0.09 if site in BAD_SITES else 0.015
                result = rng.choices(["completed", "dropped", "failed"], weights=[1 - drop_p - 0.01, drop_p, 0.01])[0]
                if result == "dropped":
                    dur = rng.randint(5, dur)
                if result == "failed":
                    dur = 0
                if plan.startswith("P-PRE") and rng.random() < 0.2:
                    charge = round(dur / 60 * 2.5, 2)
            elif event == "sms":
                charge = 1.0 if plan.startswith("P-PRE") and rng.random() < 0.3 else 0.0
            else:
                mb = round(rng.lognormvariate(3.5, 1.2), 1)
                if plan == "P-PRE-S" and rng.random() < 0.15:
                    charge = round(mb * 0.05, 2)
            rows.append((sub_id, site, event, ts.strftime("%Y-%m-%d %H:%M:%S"), dur, mb, result, charge))
    conn.executemany(
        "INSERT INTO cdrs (subscriber_id, site_id, event_type, start_time, duration_sec, data_mb, call_result, charge_pkr)"
        " VALUES (?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    counts = {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
              for t in ("plans", "cell_sites", "subscribers", "cdrs")}
    conn.close()
    return counts


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="data/telecom.db")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--subscribers", type=int, default=2000)
    a = p.parse_args()
    print(generate(a.out, seed=a.seed, subscribers=a.subscribers))
