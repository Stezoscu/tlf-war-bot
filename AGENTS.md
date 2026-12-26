# Torn Market Intelligence contributor instructions

Prioritise working functionality and rapid delivery. Use automated tests as the primary quality gate. Keep reviews focused on the change, avoid repeated audits and give concise release reports.

Maintain completed-auction ingestion and existing Discord commands in this repository. Torn Faction Bot and Torn Coach have separate repositories and deployments. Never automate bidding or purchasing.

* Read [architecture](docs/ARCHITECTURE.md), [project state](docs/PROJECT_STATE.md) and the relevant CSV registers before implementation. Keep changes scoped. Preserve legacy functionality, historical evidence, checkpoint semantics and /mnt/data files.
* Railway deploys pushes to main automatically. Work within the owner's authorised deployment and activation scope without repeated sign-offs between approved stages. Do not switch branches unnecessarily. Never start a live bot for local tests.
* Reserve additional approval gates for destructive changes, significant security risks, additional costs or major architecture decisions. Never create backups or introduce infrastructure without explicit approval.
* Use read-only production diagnostics for authorised verification. Never reset checkpoints, delete volumes, overwrite raw evidence or migrate legacy balances without a specific approved plan. See [deployment](docs/DEPLOYMENT.md).
* Keep credentials in the environment. Never print or commit secrets, URLs with credentials, runtime data or unreviewed research exports. Preserve purpose-specific routing and the shared client budget of 30 requests per rolling minute per process. Keep HTTP outside transactions.
* Run the offline suite with .venv-market and the disposable PostgreSQL tests for ingestion or schema changes. Never use DATABASE_URL for tests. Report skipped tests and blockers honestly. Review git status, diff and new files before handover.
* VERSION is authoritative. Use semantic release candidates such as 0.1.2-rc.1. Update README, deployment notes, project state, changelog and relevant CSV registers when behaviour or evidence changes. CSV registers are canonical.
* Distinguish implemented, locally tested, deployed and production validated. Report assumptions, blockers, deviations and outstanding risks. Do not close findings without evidence. Stop and report immediate credential exposure, destructive actions or serious vulnerabilities for approval.

## Authorised programme through 0.9.5

[Programme 5](docs/PROGRAMME_5.md) supersedes earlier release ceilings and proposed Programme 5 scopes. Follow [next action](docs/NEXT_ACTION.md), [workflow](docs/AUTONOMOUS_DEVELOPMENT.md), [authority](docs/DEVELOPMENT_AUTHORITY.md), [requirements](docs/PRODUCT_REQUIREMENTS.md) and the release brief. Implement, test, commit, push main, deploy and verify through 0.9.5 inclusive. Respect environment controls. Preserve manual trading, existing valuation and risk gates, private records, silent opportunity monitoring, personal reminders and the 29 December evidence review. No Coach repository changes or TornW3B activation.

## Programme 6

[Programme 6](docs/PROGRAMME_6.md) extends delivery through 0.10.0 inclusive. Preserve user-initiated focused-page operation, confirmed watch edits, all triggered alerts and manual trading.

## Programme 7

[Programme 7](docs/releases/v0.11.0.md) extends authority through 0.11.0. Keep assessments on foreground visible rows. Preserve verified watch identity and separate device credentials.

[Database-first auction identification](docs/releases/v0.12.0.md) extends authority through 0.12.0. Preserve the shared budget, seller privacy, current-only index and verified watch confirmations.
