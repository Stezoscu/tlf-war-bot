# Project state — 20 December 2026

0.1.2-rc.1 is ready for review for a disabled deployment. No commit, push, configuration change, production migration or activation has occurred. REL-029 and REL-030 were accepted locally. The owner deferred database backup and restoration. There is no independently verified restore point. The earlier read-only snapshot below is the reference, not a backup-time baseline. See [release operations](DEPLOYMENT.md).

## Local release evidence

The official EDB Windows x64 18.7-4 binaries archive matched SHA-256 c9bf7cec5fc3943bd89a3212db22d23394b1b14fa021432395bd1cbd05e77347. Extracted bin, lib and share under %LOCALAPPDATA%\TornMarket\PostgreSQL-18.7\pgsql. No permanent service or system PATH change. pg_dump, pg_restore, psql, initdb, postgres and pg_ctl report 18.7. PostgreSQL 17.12 and .venv-market remain available.

All 82 tests passed on PostgreSQL 18.7 using Python 3.12.10, including 20 database tests (15 dependency warnings, 26.86s). A separate disposable synthetic v2 rehearsal used 599240 rows, 14 old timestamps and 6054 fingerprints. Migration to v3, rerun and approved anchor bootstrap preserved the row count and aggregate row digest, all fingerprints and the historical checkpoint. The first local migration took 0.031s. This was synthetic, with no real payload, backup or restore validation. The temporary cluster was removed.

## Authorised production snapshot at 19:47:49 UTC

The reviewed auction_preflight.sql ran once on balanced-elegance / production / Postgres via Railway SSH. The read-only transaction reported on and completed. The application source matched Stezoscu/tlf-war-bot. PostgreSQL 18.7, schema versions 1 and 2, 599240 raw rows, 6054 pages and fingerprints, 605307 returned observations including overlaps. Historical state was complete with no recorded error. The last checkpoint update was 8 December 22:09:44 UTC, earlier than the reported 11 December status date. Primary-key B-trees only on the four inspected tables. One client at snapshot out of 100 server slots, three reserved for superusers.

Database 375019199 bytes. auction_raw 365371392 bytes including 20684800 index bytes. auction_pages 1392640 bytes, auction_backfill 65536 bytes. Railway PostgreSQL volume 639.623168 of 5000 MB and legacy /mnt/data volume 50.704384 of 500 MB. Use the installed 18.7 tools for any future separately authorised backup.

Zero malformed timestamps, ID mismatches, future or post-ingestion candidates. Fourteen positive numeric timestamps are implausible. IDs 1, 2, 3, 4, 6, 74491, 63, 57, 58, 60, 56, 59 and 62 date to January 1970. ID 61 dates to April 1974. Retain all as historical evidence. The next row after a 1221909287-second gap is ID 7 at 1357916218 (11 January 2013 14:56:58 UTC), followed by IDs 8–11 the same day. Approved inclusive cutoff 1357916218. Exclude earlier timestamps from trusted checkpoints and future time-based analysis. The original rows remain unchanged.

The latest candidate was ID 597224 at 1796582450. Of the 100 newest ID/timestamp pairs, 85 matched tests/fixtures/auction_100.json. The approved anchor is the oldest shared pair, ID 597130 at 1796566925 (6 December 2026 14:22:05 UTC). It precedes the newest timestamp by 15525 seconds. First floor with the default overlap would be 1796563325. These values have not been applied to Railway. Sampling cannot prove complete publication.

Historical points authentication recovery and Sleepy Checker Bot retirement were reported previously. Basic Item Market price monitoring remains. No listing pipeline, valuation, automatic trading, legacy migration or new service.
