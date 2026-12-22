# Programme 2 release evidence

## 0.5.0-rc.1 Legacy financial evidence

JSON stays authoritative. Two source accounts contain integer balances only, including support for loans. The insurance cursor is a timestamp and 25 coverage events carry sender, timestamp, coverage end and message. Preserve three-hour rules. Store only sender, time, coverage end and occurrence identity in PostgreSQL. Trading stays separate. No historical cash events inferred.

Schema 10 compares opening plus signed deltas every five minutes. /bank_history returns the caller's last ten mirrored entries. Existing administrator commands use interaction receipts and the original single-process file writer. Corrections use compensating /bank_adjust. If interrupted between writes a pending receipt blocks that account until manual comparison. Never replay automatically. Compare totals before any future read switch. No switch authorised by this implementation.

Railway 3055b15 · Schema 10, 46 commands, two balances equal and 25/25 insurance rows. No pending receipts, auction backlog, primary failures or live deliveries at 15:45 UTC.

## 0.5.1-rc.1 Portfolio and capital

/portfolio shows four open positions per page. Use /ledger for purchases, listings, sales, corrections, category concentration and date details. Match /equipmentprofile owned and equipped flags by exact UID. No private Torn inventory scope requested. No inferred disposals. Verify listings and bids manually. Save marks with the save option to compare later fair prices in the same position revision history. Missing, conflicting and unreliable evidence suppresses marks.

Confirmed expenditure comes only from manual ledger transactions. Active watch limits indicate potential exposure. Linked watches and held UIDs are excluded. Bid commitments are self-reported, never automatically confirmed, and unknown amounts block resale screening. Headroom excludes gains and personal inventory. Resale release is a page subtotal only.
