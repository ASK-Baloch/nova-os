import io
import os
import unittest
from datetime import datetime
from unittest.mock import patch

import agents
import app as nova
import test_suite


class Workforce(unittest.TestCase):
    login=test_suite.Workflows.login
    make_user=test_suite.Workflows.make_user
    accept_password=test_suite.Workflows.accept_password
    project=test_suite.Workflows.project
    task=test_suite.Workflows.task
    change=test_suite.Workflows.change
    record=test_suite.Workflows.record

    def setUp(self):
        test_suite.Workflows.setUp(self)
        self.clock=patch.object(nova,'local_now',return_value=datetime(2026,7,31,18,35,tzinfo=nova.TZ))
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.environment=patch.dict(os.environ,{'NOVA_LOCAL_MODEL':'','NOVA_AI_MODEL':''})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def act(self,client,action,status=200,**fields):
        r=client.post('/api/agents',json=dict(action=action,**fields))
        self.assertEqual(r.status_code,status,r.text)
        return r.json()

    def dashboard(self,client):
        r=client.get('/api/dashboard')
        self.assertEqual(r.status_code,200,r.text)
        return r.json()['workforce']

    def test_schedule_reports_and_pause(self):
        self.task(self.project(),self.head_id,'Engineering only','2026-07-01')
        self.client.post('/api/records',json=dict(kind='income',dept='Commercial',title='Payment',day=nova.today(),cents=67890))
        self.assertEqual(agents.cycle(nova),10)
        self.assertEqual(agents.cycle(nova),0)
        nova.init()
        self.assertEqual(agents.cycle(nova),0)
        history=self.dashboard(self.client)['runs']
        self.assertTrue(any(r['slot']=='Weekly 2026-07-31' for r in history))
        self.assertTrue(any(r['slot']=='Monthly 2026-07' for r in history))
        self.assertEqual(history[0]['agent'],'NOVA')
        self.assertIn('678.90',history[0]['summary'])
        with nova.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM agent_mail WHERE dedup LIKE 'alert:%'").fetchone()[0],2)
        self.assertEqual({r['agent'] for r in self.dashboard(self.other)['runs']},{'NEXUS'})
        self.assertNotIn('678.90',str(self.dashboard(self.head)))
        self.assertIn('1 overdue',self.dashboard(self.head)['runs'][0]['summary'])
        for op in ('pause','resume','configure','run','limit'):
            self.act(self.head,op,403)
        self.act(self.client,'pause')
        self.assertEqual(agents.cycle(nova,True),0)
        self.act(self.client,'run',409)
        self.assertEqual(self.head.post('/api/assistant',json={'question':'agenda'}).status_code,409)
        self.act(self.client,'resume')
        self.act(self.client,'configure',422,agent='ATLAS',text='Review',times='25:61')
        self.act(self.client,'configure',agent='ATLAS',level=0,text='Review',times='09:00')
        self.assertEqual(self.act(self.client,'run')['count'],7)
