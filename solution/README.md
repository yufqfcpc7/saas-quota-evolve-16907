# Solution patches

reference.patch is the primary implementation. It uses one service
lock, a quota reservation helper, digest lookup by key prefix, a
tiered billing function and an append only ledger.

alt_impl.patch is an independent implementation. It uses per tenant
locks, reserved unit counters, incremental usage counters, a replay
cache, digest scanning across key records and a regex route table for
HTTP dispatch. Both patches mirror accepted processing to Postgres
and Redis when those hosts are configured, and both are verified
against the same offline and live suites.
