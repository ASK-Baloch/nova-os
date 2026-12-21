import os
import tempfile
import unittest
from pathlib import Path
from datetime import timedelta
from fastapi.testclient import TestClient
import app as nova

class TestNova(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        nova.DB=Path(self.tmp.name)/'test.sqlite'
        nova.AGENT_ENABLED=False
        nova.SECURE=False
        nova._attempts.clear()
        nova.init()
        nova.create_admin('admin@example.test','Admin','test-only-long-password')
        self.client=TestClient(nova.app)
        self.pw='test-only-long-password'
        self.login('admin@example.test')
    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()
    def login(self,email,client=None):
        cl=client or self.client
        r=cl.post('/api/login',json={'email':email,'password':self.pw})
        self.assertEqual(r.status_code,200,r.text)
        return r.json()
    def make_user(self,name,dept,role):
        email=name+'@example.test'
        r=self.client.post('/api/users',json={'name':name,'email':email,'title':'Engineer','dept':dept,'role':role,'password':self.pw})
        self.assertEqual(r.status_code,201,r.text)
        return r.json()['id'],email
    def accept_password(self,email):
        c=TestClient(nova.app)
        u=self.login(email,c)
        self.assertEqual(u['must_change'],1)
        self.assertEqual(c.get('/api/dashboard').status_code,403)
        self.assertEqual(c.post('/api/password',json={'current':self.pw,'new':'changed-test-password'}).status_code,200)
        self.assertEqual(c.get('/api/me').status_code,401)
        r=c.post('/api/login',json={'email':email,'password':'changed-test-password'})
        self.assertEqual(r.status_code,200,r.text)
        return c
    def project(self,dept='Technology'):
        r=self.client.post('/api/projects',json={'name':'Build','description':'Test project','dept':dept})
        self.assertEqual(r.status_code,201,r.text)
        return r.json()['id']
    def task(self,project,assignee,title='Task',due=None):
        if due is None: due=nova.today()
        r=self.client.post('/api/tasks',json={'title':title,'project_id':project,'assignee':assignee,'due_date':due,'priority':'high'})
        self.assertEqual(r.status_code,201,r.text)
        return r.json()['id']
    def test_edit_details(self):
        head,email=self.make_user('lead','Technology','head')
        dev,member_email=self.make_user('dev','Technology','member')
        other,_=self.make_user('sales','Marketing & BD','member')
        p=self.project()
        q=self.project('Marketing & BD')
        t=self.task(p,dev)
        foreign=self.task(q,other)
        shared=self.task(q,dev)
        lead=self.accept_password(email)
        member=self.accept_password(member_email)
        self.addCleanup(lead.close)
        self.addCleanup(member.close)
        data=dict(title='Revised',description='Scope',priority='urgent',project_id=p,
                  assignee=head,due_date=(nova.local_now().date()+timedelta(days=1)).isoformat())
        def edit(client,task=t,**changes):
            return client.put(f'/api/tasks/{task}/details',json={**data,**changes}).status_code
        self.assertEqual(edit(member),403)
        self.assertEqual(edit(lead,foreign),404)
        self.assertEqual(edit(lead,shared),403)
        self.assertEqual(edit(lead,project_id=q),403)
        self.assertEqual(edit(lead,assignee=other),403)
        self.assertEqual(edit(lead,priority='invalid'),422)
        self.assertEqual(edit(lead,status='done'),422)
        self.assertEqual(member.patch(f'/api/tasks/{t}',json={'status':'blocked','blocker':'Waiting'}).status_code,200)
        self.assertEqual(edit(lead),200)
        row=next(r for r in lead.get('/api/dashboard').json()['tasks'] if r['id']==t)
        self.assertEqual({k:row[k] for k in data},data)
        self.assertEqual((row['status'],row['blocker']),('blocked','Waiting'))
        self.assertEqual(member.patch(f'/api/tasks/{t}',json={'status':'done'}).status_code,404)
        self.assertEqual(edit(self.client,shared,assignee=other),200)
        self.assertIn('task_edited',self.client.get('/api/audit').text)

    def test_health_and_auth(self):
        self.assertEqual(self.client.get('/healthz').json(),{'status':'ok'})
        with TestClient(nova.app) as c:
            self.assertEqual(c.get('/api/dashboard').status_code,401)
            self.assertEqual(c.post('/api/login',json={'email':'admin@example.test','password':'wrong'}).status_code,401)
        self.assertEqual(self.client.get('/api/dashboard').json()['counts']['total'],0)
    def test_task_access_and_password_change(self):
        a,ae=self.make_user('dev','Technology','member')
        b,be=self.make_user('marketing','Marketing & BD','member')
        p=self.project()
        t=self.task(p,a)
        ac=self.accept_password(ae)
        bc=self.accept_password(be)
        self.addCleanup(ac.close);self.addCleanup(bc.close)
        self.assertEqual(len(ac.get('/api/dashboard').json()['tasks']),1)
        self.assertEqual(len(bc.get('/api/dashboard').json()['tasks']),0)
        self.assertEqual(bc.patch(f'/api/tasks/{t}',json={'status':'done'}).status_code,404)
        self.assertEqual(ac.patch(f'/api/tasks/{t}',json={'status':'blocked'}).status_code,422)
        self.assertEqual(ac.patch(f'/api/tasks/{t}',json={'status':'blocked','blocker':'Waiting for API'}).status_code,200)
        self.assertEqual(ac.get('/api/reports').status_code,403)
        self.assertEqual(ac.post('/api/projects',json={'name':'Unauthorized','dept':'Technology'}).status_code,403)
        self.assertEqual(self.client.get('/api/reports').json()['live']['counts']['blocked'],1)
    def test_head_department_access(self):
        head,he=self.make_user('lead','Technology','head')
        tech,te=self.make_user('engineer','Technology','member')
        market,me=self.make_user('seller','Marketing & BD','member')
        p=self.project()
        q=self.project('Marketing & BD')
        self.task(p,tech,'Tech task')
        foreign=self.task(q,market,'Marketing task')
        c=self.accept_password(he);self.addCleanup(c.close)
        dashboard=c.get('/api/dashboard').json()
        self.assertEqual(len(dashboard['tasks']),1)
        self.assertEqual({m['dept'] for m in dashboard['members']},{'Technology'})
        self.assertEqual(c.patch(f'/api/tasks/{foreign}',json={'status':'done'}).status_code,404)
        self.assertEqual(c.post('/api/tasks',json={'title':'Bad','project_id':p,'assignee':market,'due_date':nova.today()}).status_code,403)
        self.assertEqual(c.post('/api/projects',json={'name':'Bad','dept':'Commercial'}).status_code,403)
        self.assertEqual(c.get('/api/audit').status_code,403)
        self.assertEqual(c.get('/api/reports').json()['live']['scope'],'Technology')
    def test_reports_updates_and_deduplication(self):
        uid,email=self.make_user('dev','Technology','member')
        p=self.project()
        yesterday=(nova.local_now().date()-timedelta(days=1)).isoformat()
        self.task(p,uid,'Overdue',yesterday)
        before=self.client.get('/api/reports').json()['live']
        self.assertEqual(before['counts']['overdue'],1)
        self.assertEqual(before['counts']['missing_updates'],2)
        c=self.accept_password(email);self.addCleanup(c.close)
        self.assertEqual(c.post('/api/updates',json={'completed':'Created feature','next':'Test','blocker':''}).status_code,200)
        self.assertEqual(c.post('/api/updates',json={'completed':'Updated feature','next':'Test','blocker':''}).status_code,200)
        self.assertEqual(len(self.client.get('/api/updates').json()),1)
        self.assertEqual(self.client.get('/api/reports').json()['live']['counts']['missing_updates'],1)
        r=self.client.post('/api/reports/run',json={})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(len(self.client.get('/api/reports').json()['history']),1)
        first=nova.run_report('all','test-slot')
        self.assertEqual(first,nova.run_report('all','test-slot'))
    def test_cross_site_and_logout(self):
        r=self.client.post('/api/projects',json={'name':'Bad','dept':'Technology'},headers={'Origin':'https://other.example'})
        self.assertEqual(r.status_code,403)
        self.assertEqual(self.client.post('/api/logout',json={}).status_code,200)
        self.assertEqual(self.client.get('/api/dashboard').status_code,401)

if __name__=='__main__': unittest.main()
