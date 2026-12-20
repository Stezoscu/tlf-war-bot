-- Production requires separate approval. Run the entire script off peak with ON_ERROR_STOP.
-- Read-only v2/v3 snapshot. No payloads, cursor links, login names or query text.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '60s';
SET LOCAL idle_in_transaction_session_timeout = '90s';
SET LOCAL TIME ZONE 'UTC';

SELECT now() AS snapshot_utc, current_setting('transaction_read_only') AS read_only,
       current_setting('server_version') AS postgres_version,
       pg_database_size(current_database()) AS database_bytes,
       current_setting('max_connections')::int AS server_limit,
       current_setting('superuser_reserved_connections')::int AS superuser_reserved,
       coalesce(current_setting('reserved_connections',true)::int,0) AS other_reserved,
       count(*) AS server_clients,
       count(*) FILTER (WHERE datname=current_database()) AS database_clients
FROM pg_stat_activity WHERE backend_type='client backend';

SELECT version, applied_at FROM market_schema_version ORDER BY version;
SELECT complete, pages, updated_at, last_error IS NOT NULL AS has_error
FROM auction_backfill WHERE id=1;
SELECT count(*) AS fingerprints, sum(row_count) AS returned_including_overlaps FROM auction_pages;

-- Resolve the same tables as the application. Report ordinary index columns only.
WITH tables AS (
 SELECT name, to_regclass(name) AS rel
 FROM unnest(ARRAY['auction_raw','auction_pages','auction_backfill',
                   'auction_live_state','auction_anomaly','market_schema_version']) name
)
SELECT t.name, pg_table_size(rel) AS table_including_toast_bytes,
       pg_indexes_size(rel) AS indexes_bytes, pg_total_relation_size(rel) AS total_bytes,
       pg_size_pretty(pg_total_relation_size(rel)) AS total_size,
       ARRAY(SELECT format('%s %s (%s)%s%s', c.relname, am.amname,
                    (SELECT string_agg(coalesce(a.attname::text,'<expression>'),', ' ORDER BY k.ord)
                     FROM unnest(i.indkey) WITH ORDINALITY k(num,ord)
                     LEFT JOIN pg_attribute a ON a.attrelid=t.rel AND a.attnum=k.num),
                    CASE WHEN i.indisprimary THEN ' PK' WHEN i.indisunique THEN ' UNIQUE' ELSE '' END,
                    CASE WHEN NOT i.indisvalid THEN ' INVALID' ELSE '' END)
             FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
             JOIN pg_am am ON am.oid=c.relam WHERE i.indrelid=t.rel ORDER BY c.relname) AS indexes
FROM tables t WHERE rel IS NOT NULL ORDER BY t.name;

-- Single pass over raw JSON. Reuse only compact projections for aggregates and top-N samples.
-- No guessed validity date. Inspect the first 50 and the gap between ranks 14 and 15.
-- Only after review may NULL below be replaced by a separately approved lower bound.
WITH policy AS (
 SELECT NULL::bigint AS earliest, floor(extract(epoch FROM now()))::bigint AS asof
), parsed AS (
 SELECT id, collected_at, id>0 AND coalesce(payload->'id'=to_jsonb(id),false) AS matching_id,
        jsonb_typeof(payload->'timestamp') AS kind,
        CASE WHEN jsonb_typeof(payload->'timestamp')='number'
               AND payload->>'timestamp' ~ '^-?[0-9]{1,12}$'
             THEN (payload->>'timestamp')::bigint END AS ts
 FROM auction_raw
), checked AS MATERIALIZED (
 SELECT id, collected_at, kind, ts,
        CASE WHEN ts IS NULL OR ts<=0 OR ts>253402300799 THEN 'malformed'
             WHEN ts>asof+60 THEN 'future'
             WHEN ts>asof OR ts>extract(epoch FROM collected_at) THEN 'after_clock_or_ingestion'
             WHEN NOT matching_id THEN 'id_mismatch'
             WHEN ts<earliest THEN 'below_approved_minimum'
             ELSE 'candidate' END AS category
 FROM parsed CROSS JOIN policy
), totals AS (
 SELECT count(*) AS raw_rows,
        count(*) FILTER (WHERE category='malformed') AS malformed,
        count(*) FILTER (WHERE category='future') AS future_over_60s,
        count(*) FILTER (WHERE category='after_clock_or_ingestion') AS clock_or_ingestion_review,
        count(*) FILTER (WHERE category='id_mismatch') AS id_mismatch,
        CASE WHEN (SELECT earliest FROM policy) IS NOT NULL THEN
             count(*) FILTER (WHERE category='below_approved_minimum') END AS below_approved_minimum,
        min(ts) FILTER (WHERE category='candidate') AS earliest_candidate,
        max(ts) FILTER (WHERE category='candidate') AS latest_candidate
 FROM checked
), oldest AS (
 SELECT * FROM checked WHERE category='candidate' ORDER BY ts,id LIMIT 50
), newest AS (
 SELECT * FROM checked WHERE category='candidate' ORDER BY ts DESC,id DESC LIMIT 100
), exceptions AS (
 SELECT * FROM checked WHERE category<>'candidate' ORDER BY ts NULLS FIRST,id LIMIT 100
), samples AS (
 SELECT '1_review' AS section, row_number() OVER (ORDER BY ts NULLS FIRST,id) AS pos,
        *, NULL::bigint AS next_gap_s FROM exceptions
 UNION ALL
 SELECT '2_oldest', row_number() OVER (ORDER BY ts,id), *,
        lead(ts) OVER (ORDER BY ts,id)-ts FROM oldest
 UNION ALL
 SELECT '3_anchor_review', row_number() OVER (ORDER BY ts DESC,id DESC), *,
        NULL::bigint FROM newest
)
SELECT '0_totals' AS section, 0 AS pos, to_jsonb(totals) AS evidence FROM totals
UNION ALL
SELECT section, pos, jsonb_build_object('id',id,'ts',ts,'type',kind,'category',category,
       'auction_utc',CASE WHEN ts BETWEEN 1 AND 253402300799 THEN to_timestamp(ts) END,
       'collected_at',collected_at,'next_gap_s',next_gap_s)
FROM samples ORDER BY section,pos;
COMMIT;
