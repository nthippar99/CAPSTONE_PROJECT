# Hands-on 7 evidence

Captured 2026-12-04 from the local application and SQLite database.

- [Dashboard: distribution and alert analytics](01-analytics-dashboard.png)
- [Swagger: analytics response](02-swagger-analytics.png)
- [Final dashboard](03-final-dashboard.png)

## Validation

```text
$ python -m pytest -q
49 passed, 1 warning in 3.20s

$ npm run build
tsc -b && vite build
17 modules transformed
built in 132ms

$ git diff --check
```

The warning is the existing Starlette/httpx deprecation warning. The diff
check succeeded in both the root and nested backend repositories.

## Demo and SQL

The SQLite online backup is `/home/nthippar615/netpulse-hands-on7-20261204-backup.sqlite3`.
Its integrity check passed before seeding. Both the current database integrity
check and a comparison of all original devices and alerts to the backup passed.
A later verification backup is `/home/nthippar615/netpulse-handson7-verification-7euysgye.sqlite3`;
both tables matched it after the repeatability check.

```text
First seed:  Demo alerts inserted: 4; IDs: [5, 6, 7, 8]
Second seed: Demo alerts inserted: 0; IDs: [5, 6, 7, 8]
```

The current inventory has 26 devices (17 online, 9 offline) and eight alerts,
including four existing alerts. The joined and grouped alert counts have one
device satisfying `HAVING COUNT(alerts.id) > 1`: Chennai-Edge-Router, with
three alerts. The latest-alert subquery selects ID 7 for that device and ID 8
for Step 6 Registration Check. A left join includes devices with no alerts.
Total alerts include orphan rows; per-device and latest-alert results require
an existing device match.

SQLite's query planner scans the small alerts table, uses the device primary-key
index, and uses temporary structures for grouping or ordering. The left join
may use an automatic covering index. The latest correlated subquery scans the
alerts table; no permanent index was added for this small local database.

After backing up, remove only these exact marked demo messages with:

```bash
python -m scripts.seed_demo_alerts --cleanup
```