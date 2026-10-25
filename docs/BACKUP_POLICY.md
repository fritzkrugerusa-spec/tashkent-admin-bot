# Backup policy

No production backup is available to this task. A safe deployment requires encrypted offsite SQLite/DB backup, Sheets export, checksum, retention policy and a successful isolated restore drill. Render's local filesystem must not be treated as durable storage.

Recommended initial targets: define RPO/RTO with the owner, retain multiple generations, restrict credentials, test restore before every financial schema cutover and record counts/balances before and after restore.
