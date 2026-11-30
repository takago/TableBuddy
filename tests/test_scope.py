"""Pure scope tests and optional real DuckDB/SQLGlot integration tests."""
import ast
import pathlib
import threading
import unittest
import importlib.util

SOURCE=pathlib.Path(__file__).resolve().parents[1]/'tablebuddy'/'app.py'

def fixtures():
    return {f't{i}': {'table':f't{i}','upload_id':u,'file':'same.xlsx','sheet':s,'columns':{'score':'DOUBLE'},'rows':1} for i,u,s in [(1,'a','Results'),(2,'a','Other'),(3,'b','Results')]}

class ScopeTest(unittest.TestCase):
    def setUp(self):
        tree=ast.parse(SOURCE.read_text())
        tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in {'scope_snapshot','scope_key','source_info'}]
        self.ns={'meta':fixtures(),'lock':threading.RLock()}
        exec(compile(tree,str(SOURCE),'exec'),self.ns)
    def names(self,mode,selected=''):
        return [v['table'] for v in self.ns['scope_snapshot'](mode,selected)['tables']]
    def test_all(self): self.assertEqual(self.names('all'),['t1','t2','t3'])
    def test_file(self): self.assertEqual(self.names('file','t1'),['t1','t2'])
    def test_sheet(self): self.assertEqual(self.names('sheet','t3'),['t3'])
    def test_invalid(self):
        for mode,selected in [('bad','t1'),('file',''),('sheet','t4')]:
            with self.assertRaises(ValueError): self.names(mode,selected)
    def test_snapshot(self):
        snapshot=self.ns['scope_snapshot']('all')
        del self.ns['meta']['t1']
        self.assertEqual(len(snapshot['tables']),3)
        self.assertNotEqual(self.ns['scope_key'](snapshot),self.ns['scope_key'](self.ns['scope_snapshot']('all')))

@unittest.skipUnless(all(importlib.util.find_spec(x) for x in ('duckdb','sqlglot','multipart')), 'DuckDB/SQLGlot/multipart not installed')
class ScopeIntegrationTest(unittest.TestCase):
    def setUp(self):
        from tablebuddy import app as a
        self.a=a
        a.reset()
        for u,s in [('a','Results'),('a','Other'),('b','Results')]: a.register('same.xlsx',s,[['score'],[3]],1,u)
        self.t1,self.t2,self.t3=list(a.meta)
    def tearDown(self): self.a.reset()
    def test_execute_and_reject(self):
        a=self.a; scope=a.scope_snapshot('file',self.t1)
        r=a.run_sql(f'SELECT * FROM {self.t1} UNION ALL SELECT * FROM {self.t2}',scope)
        self.assertEqual(len(r['rows']),2)
        self.assertEqual([v['table'] for v in r['sources']],[self.t1,self.t2])
        for query in [f'SELECT * FROM {self.t3}',f'SELECT * FROM {self.t1} UNION ALL SELECT * FROM {self.t3}',f'WITH {self.t3} AS (SELECT 1) SELECT * FROM {self.t3}']:
            with self.assertRaises(ValueError): a.run_sql(query,scope)
    def test_removed_scope(self):
        a=self.a; scope=a.scope_snapshot('sheet',self.t1); a.delete_file('a')
        with self.assertRaises(ValueError): a.run_sql('SELECT 1',scope)
