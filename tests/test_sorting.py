import unittest
from tablebuddy.sorting import sort_rows

class SortingTest(unittest.TestCase):
    def test_numbers(self):
        values=['1','10','2','001','-2.5','0','1e2','9007199254740993','9007199254740992',None,'','abc']
        rows=[[i,v] for i,v in enumerate(values)]
        self.assertEqual([r[1] for r in sort_rows(rows,1)],['-2.5','0','1','001','2','10','1e2','9007199254740992','9007199254740993','abc',None,''])
        self.assertEqual([r[1] for r in sort_rows(rows,1,True)],['abc','9007199254740993','9007199254740992','1e2','10','2','1','001','0','-2.5',None,''])
        self.assertEqual([r[1] for r in rows],values)
    def test_mixed(self):
        self.assertEqual(sort_rows([[10],['2'],[1],[''],[None]],0),[[1],['2'],[10],[''],[None]])
