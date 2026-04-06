"""Optional extra demo data seeding for DAO Digital Twin Bridge."""

import datetime
import random
import sqlite3


DB = "./digital_twin.db"
rng = random.Random(99)
now = datetime.datetime.utcnow()


def ts(hours_ago: int = 0) -> str:
    return (now - datetime.timedelta(hours=hours_ago)).isoformat()


def main() -> None:
    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    for twin_id, base_temp in [(2, 47.0), (3, 20.5), (4, 62.0)]:
        for hours_ago in range(12, 0, -1):
            cur.execute(
                """
                INSERT INTO telemetry_records
                  (twin_id, source_platform, property_name, value_raw, value_numeric, unit, quality, recorded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    twin_id,
                    "seed-script",
                    "temperature",
                    str(round(base_temp + rng.gauss(0, 2.5), 2)),
                    round(base_temp + rng.gauss(0, 2.5), 2),
                    "C",
                    1.0,
                    ts(hours_ago),
                ),
            )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    main()
