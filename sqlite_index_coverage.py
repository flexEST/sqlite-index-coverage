#!/usr/bin/env python3
"""Report structural SQLite foreign-key child index coverage."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing


ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")

def identifier_key(name):
    return name.translate(ASCII_LOWER)


def audit(path):
    uri = Path(path).resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute('PRAGMA query_only = ON')
        db.execute('PRAGMA trusted_schema = OFF')
        tables = sorted((r[1], r[4]) for r in db.execute('PRAGMA main.table_list')
                        if r[2] == 'table' and not r[1].startswith('sqlite_'))
        report = []
        for table, without_rowid in tables:
            fk = defaultdict(list)
            for row in db.execute("SELECT * FROM pragma_foreign_key_list(?, 'main')", (table,)):
                fk[row[0]].append(row)
            if not fk:
                continue
            indexes = []
            pk_index = False
            for row in db.execute("SELECT * FROM pragma_index_list(?, 'main')", (table,)):
                _, name, _, origin, partial = row
                pk_index |= origin == 'pk'
                if partial:
                    continue
                parts = db.execute("SELECT * FROM pragma_index_xinfo(?, 'main') ORDER BY seqno", (name,))
                keys = [(r[2] if r[1] >= 0 else None, r[4]) for r in parts if r[5]]
                indexes.append((name, keys, 'index'))
            if not without_rowid and not pk_index:
                columns = db.execute("SELECT * FROM pragma_table_xinfo(?, 'main')", (table,))
                pk = [r for r in columns if r[5]]
                if len(pk) == 1 and pk[0][2].upper() == 'INTEGER':
                    indexes.append(('rowid alias', [(pk[0][1], None)], 'rowid'))
            for fk_id, rows in sorted(fk.items()):
                rows.sort(key=lambda r: r[1])
                child = [r[3] for r in rows]
                normalized = list(map(identifier_key, child))
                candidates = []
                for name, keys, kind in sorted(indexes):
                    prefix = keys[:len(child)]
                    names = [r[0] for r in prefix]
                    if len(names) != len(child) or None in names:
                        continue
                    prefix_normalized = list(map(identifier_key, names))
                    if sorted(prefix_normalized) == sorted(normalized):
                        candidates.append({'name': name, 'kind': kind, 'prefix': names,
                                           'same_order': prefix_normalized == normalized,
                                           'collations': [r[1] for r in prefix]})
                report.append({'table': table, 'foreign_key_id': fk_id,
                               'parent_table': rows[0][2], 'child_columns': child,
                               'parent_columns': [r[4] for r in rows],
                               'status': 'candidate' if candidates else 'missing',
                               'candidates': candidates})
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', help='Existing SQLite database file (opened read-only)')
    parser.add_argument('--json', action='store_true', help='Emit machine-readable JSON')
    args = parser.parse_args(argv)
    if sqlite3.sqlite_version_info < (3, 37):
        parser.exit(2, 'error: SQLite 3.37 or newer is required\n')
    try:
        report = audit(args.database)
    except (sqlite3.Error, OSError, ValueError) as exc:
        parser.exit(2, f'error: {exc}\n')
    missing = sum(r['status'] == 'missing' for r in report)
    if args.json:
        print(json.dumps({'foreign_keys': report, 'missing_count': missing}, ensure_ascii=False))
    else:
        for row in report:
            cols = ', '.join(row['child_columns'])
            matches = ', '.join(
                c['name'] + (' (reordered)' if not c['same_order'] else '')
                for c in row['candidates']
            )
            print(f"{row['status'].upper():9s} {row['table']}({cols}) -> {row['parent_table']}"
                  + (f"  [{matches}]" if matches else ''))
        print(f'{missing} of {len(report)} foreign keys lack a structural child index candidate.')
    return 1 if missing else 0


if __name__ == '__main__':
    sys.exit(main())
