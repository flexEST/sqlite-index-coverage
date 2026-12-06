# SQLite Index Coverage

Find foreign keys whose **child-side** columns lack an index covering the complete lookup prefix. During parent deletes or key updates, child lookups without such an index can scan the child table. This tool opens a local database read-only and inspects only schema metadata; it never reads table rows or runs migrations.

## Run the demo

Requires Python 3.9+ with SQLite 3.37+; no dependencies to install.

```sh
python examples/make_demo.py demo.sqlite
python sqlite_index_coverage.py demo.sqlite
python sqlite_index_coverage.py demo.sqlite --json
python -m unittest -v
```

The fixture has a composite relationship indexed in reverse column order for `shipments`, which is structurally suitable for equality on both key columns. The partial index on `returns` does not cover all possible references, so that relationship is flagged and the audit exits 1. For your own database, use the path to an existing SQLite file (or an appropriate local backup).

## How candidates are identified

- A candidate has all child columns in its first *N* index key positions, where *N* is the foreign key's arity. Equality on every key allows reordered prefixes. Extra trailing key columns are fine; leading unrelated columns or expression keys are not.
- Unique constraints, ordinary indexes, and declared primary keys can qualify. A single-column true `INTEGER PRIMARY KEY` rowid alias also qualifies. Partial indexes and rowid/payload parts that are not index keys do not qualify.
- This is a structural check, not a promise about query plans. In particular, SQLite's foreign-key comparison uses the parent key collation, which might not match the child index. The JSON output lists candidate index collations for review. It does not grade parent indexes, check FK violations, or estimate performance.

Exit 0: no missing candidates. Exit 1: findings. Exit 2: usage, input, or database error. JSON includes each FK's table, columns, candidate details, and aggregate missing count. Results are deterministic for the same database schema.

MIT license.
