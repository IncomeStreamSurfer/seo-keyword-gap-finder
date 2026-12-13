"""Offline regression tests. No account or credits required."""
import unittest
from app import scan, domain, cluster

FORM = dict(site='https://www.example.org/store', market='2372',
            login='test@example.org', password='fixture', focus='blue')


class TestScan(unittest.TestCase):
    def setUp(self):
        self.calls = []

    def fixture(self, endpoint, task, auth):
        self.calls.append((endpoint, task))
        self.assertEqual(task['location_code'], 2372)
        if endpoint == 'competitors_domain':
            items = [dict(domain=s, intersections=100-i) for i,s in enumerate(
                ['reddit.com','example.org','one.test','two.test'])]
        elif endpoint == 'relevant_pages':
            items = [dict(page_address='https://example.org/collections/blue-boots')]
        else:
            self.assertFalse(task['intersections'])
            self.assertEqual(task['target2'], 'example.org')
            self.assertEqual(task['filters'][-1],'%blue%')
            items = [dict(keyword_data=dict(keyword=q, keyword_info=dict(search_volume=90, cpc=0.5)),
                          first_domain_serp_element=dict(url='https://'+task['target1']+'/'+q.replace(' ','-'),rank_group=5))
                     for q in ['blue boots','blue shoes']]
        return dict(cost=.012+.00012*task['limit'],tasks=[dict(status_code=20000,result=[dict(items=items)])])

    def test_auto(self):
        r = scan(FORM,self.fixture)
        self.assertEqual(r['cost'],.0954)
        self.assertEqual(r['rivals'],['one.test','two.test'])
        self.assertEqual(r['calls'],4)
        self.assertEqual([x['action'] for x in r['groups']],['Improve','New page'])
        self.assertEqual(r['groups'][0]['volume'],90)
        self.assertEqual(r['groups'][0]['sites'],2)
        self.assertNotIn('fixture', str(r))

    def test_manual(self):
        r=scan(dict(FORM,rivals='rival.test',pages='/blue-shoes'),self.fixture)
        self.assertEqual(r['calls'],2)
        self.assertEqual(r['groups'][1]['action'],'Improve')
        self.assertEqual(self.calls[0][0],'relevant_pages')

    def test_zero(self):
        r=scan(FORM,lambda *a: dict(cost=.012,tasks=[dict(status_code=40102,result=None)]))
        self.assertFalse(r['groups'])
        self.assertTrue(r['warning'])
        self.assertEqual(r['calls'],1)

    def test_invalid(self):
        for bad in ['localhost','file:///etc/hosts','https://user:pass@website.com','127.0.0.1']:
            with self.assertRaises(ValueError):
                domain(bad)
        for override in [dict(rivals='a.com,b.com,c.com'),dict(focus='%'),dict(market=1)]:
            with self.assertRaises(ValueError):
                scan(dict(FORM,**override),self.fixture)
        self.assertFalse(self.calls)

    def test_partial(self):
        def expensive(*args):
            data=self.fixture(*args)
            data['cost']=.099
            return data
        result=scan(FORM,expensive)
        self.assertEqual(len(self.calls),1)
        self.assertIn('limit',result['warning'])

    def test_no_inventory(self):
        rows=[dict(host='rival.test',q=q,url='https://rival.test/boots',rank=2)
              for q in ['blue boots','boots blue']]
        groups=cluster(rows,[])
        self.assertEqual(len(groups),1)
        self.assertEqual(groups[0]['action'],'Review')
        self.assertIsNone(groups[0]['volume'])


if __name__ == '__main__':
    unittest.main()
