# Programme 2 release evidence

## 0.5.0-rc.1 Legacy financial evidence

JSON stays authoritative. Two source accounts contain integer balances only, including support for loans. The insurance cursor is a timestamp and 25 coverage events carry sender, timestamp, coverage end and message. Preserve three-hour rules. Store only sender, time, coverage end and occurrence identity in PostgreSQL. Trading stays separate. No historical cash events inferred.

Schema 10 compares opening plus signed deltas every five minutes. /bank_history returns the caller's last ten mirrored entries. Existing administrator commands use interaction receipts and the original single-process file writer. Corrections use compensating /bank_adjust. If interrupted between writes a pending receipt blocks that account until manual comparison. Never replay automatically. Compare totals before any future read switch. No switch authorised by this implementation.
