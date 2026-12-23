"""Optional Windows Chrome smoke test using a disposable local workspace."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time

import httpx
import uvicorn
from websockets.sync.client import connect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import app as nova


def wait_for(probe):
    end=time.monotonic()+15
    while time.monotonic()<end:
        if probe():
            return
        time.sleep(.1)
    raise TimeoutError(probe)


def smoke():
    chrome=Path(os.environ['ProgramFiles'])/'Google/Chrome/Application/chrome.exe'
    with tempfile.TemporaryDirectory(dir=ROOT,ignore_cleanup_errors=True) as tmp:
        profile=Path(tmp)/'profile'
        nova.DB=Path(tmp)/'smoke.sqlite'
        nova.SECURE=False
        nova.AGENT_ENABLED=True
        os.environ['NOVA_AI_MODEL']=os.environ['NOVA_LOCAL_MODEL']=''
        password=secrets.token_urlsafe(25)
        nova.create_admin('local@example.test','Test',password)
        sock=socket.socket()
        sock.bind(('127.0.0.1',0))
        origin='http://127.0.0.1:'+str(sock.getsockname()[1])
        server=uvicorn.Server(uvicorn.Config(nova.app,log_level='error'))
        worker=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
        worker.start()
        wait_for(lambda:server.started)
        browser=subprocess.Popen([str(chrome),'--headless=new','--remote-debugging-port=0',
            '--user-data-dir='+str(profile),'--no-first-run','--disable-background-networking',
            '--disable-sync','--disable-extensions','--no-default-browser-check',origin],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            portfile=profile/'DevToolsActivePort'
            wait_for(portfile.exists)
            debug='http://127.0.0.1:'+portfile.read_text().splitlines()[0]
            targets=httpx.get(debug+'/json/list',trust_env=False).json()
            url=next(p['webSocketDebuggerUrl'] for p in targets if p['type']=='page')
            with connect(url,origin=None) as ws:
                def js(expression):
                    ws.send(json.dumps(dict(id=1,method='Runtime.evaluate',params=dict(
                        expression=expression,returnByValue=True))))
                    while True:
                        msg=json.loads(ws.recv(timeout=10))
                        if msg.get('id')==1:
                            result=msg['result']
                            if 'exceptionDetails' in result:
                                raise RuntimeError(result['exceptionDetails']['text'])
                            return result['result'].get('value')
                def wait(selector):
                    wait_for(lambda:js(f'!!document.querySelector({json.dumps(selector)})'))
                def click(selector):
                    wait(selector)
                    js(f'document.querySelector({json.dumps(selector)}).click()')
                wait('#login')
                js("document.querySelector('[name=email]').value='local@example.test'")
                js("document.querySelector('[name=password]').value="+json.dumps(password))
                click('#login button')
                click('[data-page=workforce]')
                click('[data-agent-op=run]')
                wait('#agent-summary')
                wait_for(lambda:js("!!document.querySelector('[data-agent-op=run]:enabled')"))
                assert js("document.querySelector('#agent-history').selectedOptions[0].textContent.startsWith('NOVA')")
                click('[data-page=assistant]')
                click('[data-agent-op=prompt]')
                click('#ask button.primary')
                wait('#agent-notes details')
                assert js("document.querySelector('#answer').textContent.includes('Local rules')")
                click('[data-agent-op=support]')
                js("document.querySelector('#modal-form textarea').value='Help with scope'")
                click('#modal-form [type=submit]')
                wait_for(lambda:js("!document.querySelector('dialog[open]')"))
                click('[data-page=workforce]')
                wait('[data-agent-op=send]')
                print('Browser smoke passed: login, agent run, executive report, assistant, support.')
                ws.send(json.dumps(dict(id=2,method='Browser.close')))
        finally:
            try:
                browser.wait(timeout=5)
            except subprocess.TimeoutExpired:
                browser.terminate()
                browser.wait(timeout=5)
            server.should_exit=True
            worker.join(5)


if __name__=='__main__':
    smoke()
