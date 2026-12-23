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

    def test_dependency_review_and_auto_dispatch(self):
        a=self.task(self.project(),self.head_id,'Private build')
        b=self.task(self.project('Commercial'),self.other_id,'Private customer')
        self.change(self.client,'link',a,value=b)
        agents.cycle(nova)
        job=self.dashboard(self.head)['jobs'][0]
        self.assertEqual(job['state'],'proposed')
        self.assertIsNone(job['prerequisite'])
        self.assertFalse(self.dashboard(self.other)['jobs'])
        self.act(self.other,'send',403,id=job['id'])
        self.act(self.head,'send',id=job['id'])
        self.act(self.head,'send',409,id=job['id'])
        received=self.dashboard(self.other)['jobs'][0]
        self.assertIsNone(received['task'])
        self.assertNotIn('Private build',str(received))
        self.act(self.head,'accept',403,id=job['id'])
        self.act(self.other,'accept',id=job['id'])
        self.act(self.other,'resolve',id=job['id'])
        self.act(self.client,'configure',agent='ATLAS',level=4,text='Priorities')
        second=self.task(self.project(),self.head_id)
        self.change(self.client,'link',second,value=b)
        agents.cycle(nova)
        agents.cycle(nova)
        jobs=self.dashboard(self.other)['jobs']
        self.assertEqual(len(jobs),2)
        self.assertEqual(jobs[0]['state'],'sent')
        self.other.patch(f'/api/tasks/{b}',json={'status':'done'})
        agents.cycle(nova)
        self.assertEqual(self.dashboard(self.other)['jobs'][0]['state'],'closed')

    def test_member_support_and_private_memory(self):
        uid,email=self.make_user('builder','Technology','member')
        client=self.accept_password(email)
        self.addCleanup(client.close)
        self.task(self.project(),uid,'Member assignment')
        self.task(self.project(),self.head_id,'Hidden assignment')
        self.act(client,'remember',agent='ATLAS',text='Use short lists')
        self.act(client,'remember',403,agent='LEDGER',text='Private')
        self.act(client,'support',destination='Commercial',text='Need a status check')
        self.act(client,'run',403)
        request=self.dashboard(client)['jobs'][0]
        self.act(client,'send',403,id=request['id'])
        self.act(self.head,'send',id=request['id'])
        self.assertNotIn('Use short lists',str(self.dashboard(self.head)))
        result=client.post('/api/assistant',json=dict(question='Plan')).json()['answer']
        self.assertIn('Member assignment',result)
        self.assertIn('Use short lists',result)
        self.assertNotIn('Hidden assignment',result)
        for agent in ('NOVA','NEXUS','LEDGER'):
            self.assertEqual(client.post('/api/assistant',json=dict(question='Report',agent=agent)).status_code,403)
        note=self.dashboard(client)['notes'][0]['id']
        self.act(self.other,'forget',403,id=note)
        self.act(client,'forget',id=note)
        agents.cycle(nova)
        self.assertFalse(self.dashboard(client)['runs'])

    def test_personal_model_context_excludes_workspace_chat(self):
        self.task(self.project(),self.head_id,'Department assignment')
        self.task(self.project(),self.client.get('/api/me').json()['id'],'My assignment')
        workspace=self.client.post('/api/assistant',json={'question':'Plan','rules':True})
        self.assertIn('Department assignment',workspace.json()['answer'])
        with patch.dict(os.environ,{'NOVA_LOCAL_MODEL':'test'}),patch('agents.infer',return_value='Plan') as infer:
            response=self.client.post('/api/assistant',json={'question':'Plan','personal':True})
            self.assertEqual(response.status_code,200)
            evidence=infer.call_args.args[1]
            self.assertIn('My assignment',evidence)
            self.assertNotIn('Department assignment',evidence)

    def test_model_budget_and_scope(self):
        self.task(self.project(),self.head_id,'Restricted build')
        self.act(self.client,'limit',id=1)
        with patch.dict(os.environ,{'NOVA_LOCAL_MODEL':'test'}),patch('agents.urllib.request.urlopen') as send:
            send.return_value=io.BytesIO(b'{"choices":[{"message":{"content":"Test plan"}}]}')
            for expected in ('Test plan','NEXUS'):
                result=self.other.post('/api/assistant',json={'question':'Plan'}).json()
                self.assertIn(expected,result['answer'])
            self.assertEqual(send.call_count,1)
            self.assertNotIn(b'Restricted build',send.call_args.args[0].data)
            self.assertNotIn('Authorization',send.call_args.args[0].headers)
        self.assertEqual(self.dashboard(self.client)['used'],1)

    def test_opt_in_executive_analysis(self):
        self.record('article',body='Private handbook details')
        self.task(self.project(),self.head_id,'Hidden title')
        self.act(self.client,'limit',id=1)
        with patch.dict(os.environ,{'NOVA_LOCAL_MODEL':'mock','NOVA_SCHEDULED_ANALYSIS':'true'}),patch('agents.urllib.request.urlopen') as send:
            send.return_value=io.BytesIO(b'{"choices":[{"message":{"content":"Ranked risks"}}]}')
            agents.cycle(nova,True)
            self.assertEqual(send.call_count,1)
            self.assertNotIn(b'Private handbook details',send.call_args.args[0].data)
            self.assertNotIn(b'Hidden title',send.call_args.args[0].data)
            self.assertIn('Ranked risks',self.dashboard(self.client)['runs'][0]['summary'])
            self.assertNotIn('Ranked risks',str(self.dashboard(self.head)))
            agents.cycle(nova,True)
            self.assertEqual(send.call_count,1)
