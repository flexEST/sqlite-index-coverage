import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).with_name('sqlite_index_coverage.py')
DEMO = CLI.parent / 'examples' / 'make_demo.py'


class CLITest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'words # spaces ?.sqlite'

    def create(self, sql):
        with sqlite3.connect(self.db) as db:
            db.executescript(sql)

    def audit(self, *args):
        return subprocess.run([sys.executable, str(CLI), str(self.db), *args],
                              capture_output=True, text=True)

    def json_audit(self, expected):
        p = self.audit('--json')
        self.assertEqual(p.returncode, expected, p.stderr)
        data = json.loads(p.stdout)
        self.assertEqual(p.stderr, '')
        return data

    def test_synthetic_demo_and_readonly(self):
        subprocess.run([sys.executable, str(DEMO), str(self.db)], check=True)
        before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        payload = self.json_audit(1)
        self.assertEqual(payload['missing_count'], 1)
        rows = {r['table']: r for r in payload['foreign_keys']}
        self.assertEqual(rows['returns']['candidates'], [])
        cand, = rows['shipments']['candidates']
        self.assertEqual(cand['prefix'], ['order_id', 'store_id'])
        self.assertFalse(cand['same_order'])
        self.assertEqual(hashlib.sha256(self.db.read_bytes()).hexdigest(), before)
        self.assertIn('structural child index candidate', self.audit().stdout)

    def test_unrelated_expression_and_trailing_keys(self):
        self.create("""
        CREATE TABLE p(a PRIMARY KEY);
        CREATE TABLE "Child's log"(strange INTEGER, stamp INTEGER,
            FOREIGN KEY(strange) REFERENCES p);
        CREATE INDEX wrong ON "Child's log"(stamp,strange);
        CREATE INDEX expr ON "Child's log"((strange+0));
        CREATE INDEX good ON "Child's log"(strange DESC,stamp);
        """)
        row, = self.json_audit(0)['foreign_keys']
        self.assertEqual(row['parent_columns'], [None])
        self.assertEqual([c['name'] for c in row['candidates']], ['good'])

    def test_rowid_and_integer_primary_key_desc(self):
        self.create("""
        CREATE TABLE parent(id INTEGER PRIMARY KEY);
        CREATE TABLE alias(id INTEGER PRIMARY KEY REFERENCES parent(id));
        CREATE TABLE not_alias(id INTEGER PRIMARY KEY DESC REFERENCES parent(id));
        """)
        rows = {r['table']: r for r in self.json_audit(0)['foreign_keys']}
        self.assertEqual(rows['alias']['candidates'][0]['kind'], 'rowid')
        self.assertEqual(rows['not_alias']['candidates'][0]['kind'], 'index')

    def test_without_rowid_secondary_index_payload_not_a_key(self):
        self.create("""
        CREATE TABLE p(a, b, PRIMARY KEY(a,b));
        CREATE TABLE c(a,b,k, PRIMARY KEY(a,k), FOREIGN KEY(a,b) REFERENCES p)
            WITHOUT ROWID;
        CREATE INDEX only_b ON c(b);
        """)
        row, = self.json_audit(1)['foreign_keys']
        self.assertEqual(row['candidates'], [])

    def test_unique_constraint_and_separate_relationships(self):
        self.create("""
        CREATE TABLE p(a PRIMARY KEY);
        CREATE TABLE child(a REFERENCES p, b REFERENCES p, UNIQUE(a));
        """)
        rows = {tuple(r['child_columns']): r for r in self.json_audit(1)['foreign_keys']}
        self.assertEqual(rows[('a',)]['status'], 'candidate')
        self.assertEqual(rows[('b',)]['status'], 'missing')

    def test_ascii_case_identifiers_match(self):
        self.create("""
        CREATE TABLE parent(id PRIMARY KEY);
        CREATE TABLE c(Name REFERENCES parent, Other, FOREIGN KEY(oThEr) REFERENCES parent);
        CREATE INDEX c_one ON c(name);
        CREATE INDEX c_two ON c(OTHER,Name);
        """)
        self.assertEqual(self.json_audit(0)['missing_count'], 0)

    def test_missing_file_is_not_created(self):
        p = self.audit('--json')
        self.assertEqual(p.returncode, 2)
        self.assertFalse(self.db.exists())
        self.assertEqual(p.stdout, '')
        self.assertIn('error:', p.stderr)


if __name__ == '__main__':
    unittest.main()
