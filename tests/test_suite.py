import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import test_app
import app as nova


class Workflows(unittest.TestCase):
    login = test_app.TestNova.login
    make_user = test_app.TestNova.make_user
    accept_password = test_app.TestNova.accept_password
    project = test_app.TestNova.project
    task = test_app.TestNova.task

    def setUp(self):
        with patch.dict(os.environ, {'TMP':str(Path.cwd()),'TEMP':str(Path.cwd())}):
            with patch.object(tempfile,'tempdir',str(Path.cwd())):
                test_app.TestNova.setUp(self)
        self.addCleanup(test_app.TestNova.tearDown,self)
        self.head_id,email=self.make_user('head','Technology','head')
        self.head=self.accept_password(email)
        self.addCleanup(self.head.close)
        self.other_id,email=self.make_user('other','Commercial','head')
        self.other=self.accept_password(email)
        self.addCleanup(self.other.close)

    def record(self,kind,**fields):
        response=self.head.post('/api/records',json=dict(kind=kind,dept='Technology',title='Private test',**fields))
        self.assertEqual(response.status_code,201,response.text)
        return response.json()['id']

    def change(self,client,action,ident,status=200,**kw):
        response=client.post('/api/workflow',json=dict(action=action,id=ident,**kw))
        self.assertEqual(response.status_code,status,response.text)

    def test_sales_and_decisions(self):
        client=self.record('contact')
        self.change(self.other,'convert',client,403)
        self.change(self.head,'convert',client)
        quote=self.record('quote',client=client,cents=1200,day=nova.today())
        self.change(self.head,'approve',quote,403)
        self.change(self.other,'approve',quote,403)
        self.change(self.client,'approve',quote)
        self.change(self.client,'reject',quote,409)
        entry=dict(kind='income',dept='Technology',title='Deposit',client=client,cents=100,day=nova.today())
        self.assertEqual(self.head.post('/api/records',json=entry).status_code,403)
        self.assertEqual(self.client.post('/api/records',json=entry).status_code,201)
        self.assertEqual(len(self.head.get('/api/dashboard').json()['records']),2)
        self.assertEqual(self.other.get('/api/dashboard').json()['records'],[])

    def test_scoped_assistant_and_rules(self):
        self.record('article',body='onboarding instructions')
        self.record('event',day=nova.today())
        self.record('rule',trigger='today')
        self.task(self.project(),self.head_id)
        data=self.head.get('/api/dashboard').json()
        key=next(x['key'] for x in data['notices'] if x['key'].startswith('rule-'))
        self.change(self.head,'read',0,text=key)
        self.assertTrue(any(x['read'] for x in self.head.get('/api/dashboard').json()['notices']))
        self.assertFalse(self.other.get('/api/dashboard').json()['notices'])
        self.assertEqual(self.other.post('/api/records',json=dict(kind='request',dept='Technology',title='Test')).status_code,403)
        with patch.dict(os.environ,{'NOVA_AI_MODEL':''}):
            for client,expected in [(self.head,True),(self.other,False)]:
                result=client.post('/api/assistant',json={'question':'onboarding'}).json()
                self.assertEqual('Private test' in result['answer'],expected)

    def test_dependencies_and_session_revocation(self):
        project=self.project()
        a,b=[self.task(project,self.head_id) for _ in range(2)]
        self.change(self.other,'link',a,404,value=b)
        self.change(self.head,'link',a,value=b)
        self.change(self.head,'link',b,409,value=a)
        self.assertEqual(self.head.patch(f'/api/tasks/{a}',json={'status':'done'}).status_code,409)
        self.change(self.other,'capacity',self.head_id,403,value=6)
        self.change(self.head,'capacity',self.head_id,value=6)
        self.change(self.head,'pause',self.other_id,403)
        self.change(self.client,'pause',self.head_id)
        self.assertEqual(self.head.get('/api/dashboard').status_code,401)
        self.change(self.client,'restore',self.head_id)
        self.assertEqual(self.head.get('/api/dashboard').status_code,401)
        nova.init()


    def test_weekly_and_mock_model(self):
        import io
        nova.run_report('Technology','Weekly baseline')
        self.task(self.project(),self.head_id,'Private task')
        nova.run_report('Technology','Weekly next')
        report=self.head.get('/api/reports').json()['history'][0]
        self.assertIn('open +1',report['payload']['recommendations'][0])
        with patch.dict(os.environ,{'OPENAI_API_KEY':'dummy','NOVA_AI_MODEL':'mock'}), patch('suite.urllib.request.urlopen') as send:
            send.return_value=io.BytesIO(b'{"output":[{"content":[{"type":"output_text","text":"Briefing"}]}]}')
            result=self.other.post('/api/assistant',json={'question':'Overview'}).json()
            self.assertEqual(result['answer'],'Briefing')
            self.assertNotIn(b'Private task',send.call_args.args[0].data)
            send.side_effect=TimeoutError()
            result=self.other.post('/api/assistant',json={'question':'Overview'}).json()
            self.assertIn('local rules',result['engine'])
