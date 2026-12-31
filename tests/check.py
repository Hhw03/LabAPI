"""Entirely local test. A temporary HTTPS provider, Windows DPAPI and the real MCP stdio subprocess."""
import os,sys,asyncio,json,time,ssl,http.server,threading,tempfile,datetime,ipaddress,unittest
from unittest.mock import patch
from pathlib import Path
tmp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
root=Path(tmp.name)
os.environ.update(LOCALAPPDATA=str(root),CODEX_HOME=str(root/'codex'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import core,worker,remote,integration,balance
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.fernet import Fernet
from cryptography.x509.oid import NameOID
key='example-unit-test-only'
class Mock(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def reply(self,data):
        if self.headers['Authorization']!='Bearer '+key:self.send_error(401);return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())
    def do_GET(self):
        assert self.path=='/v1/models'
        self.reply({'data':[{'id':'fixture-a'},{'id':'fixture-b'}]})
    def do_POST(self):
        assert self.path=='/v1/chat/completions'
        task=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        prompt=task['messages'][-1]['content']
        doc={'model':task['model'],'choices':[{'message':{'content':'模拟回复 '+prompt},'finish_reason':'stop'}]}
        if prompt!='missing':doc['usage']={'prompt_tokens':100,'completion_tokens':20}
        self.reply(doc)
def setup_server():
    k=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    n=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'localhost')])
    now=datetime.datetime.now(datetime.timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key())
       .serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(minutes=1))
       .not_valid_after(now+datetime.timedelta(hours=1))
       .add_extension(x509.BasicConstraints(ca=True,path_length=None),critical=True)
       .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),False)
       .sign(k,hashes.SHA256()))
    (root/'ca.pem').write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (root/'key.pem').write_bytes(k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    os.environ['SSL_CERT_FILE']=str(root/'ca.pem')
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(root/'ca.pem'),str(root/'key.pem'))
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Mock)
    server.socket=ctx.wrap_socket(server.socket,server_side=True)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server
def wait(j):
    for _ in range(120):
        if core.jobinfo(j)['state']!='running':return core.results(j)
        time.sleep(.125)
    raise AssertionError('worker timeout')
task={'model':'fixture-a','prompt':'本地自检'}
class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=setup_server()
        cls.url=f'https://127.0.0.1:{cls.server.server_port}/v1'
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
    def setUp(self):
        core.HOME=root/'LabAPI3'
        core.init()
        for table in ['secrets','grants','jobs','calls','settings']:core.update('DELETE FROM '+table)
        self.id=core.save(core.new('例子',self.url,key,['fixture-a']))
    def spec(self,b='1',**kw):
        return core.plan(self.id,'ABM','small',b,{'fixture-a':['2','8']},max_tokens=20,**kw)
    def test_balance_routes_and_amounts(self):
        a=dict(core.account(self.id),url=core.PRESETS['Kimi'])
        with patch('balance.http.client.HTTPSConnection') as connect:
            conn=connect.return_value
            response=conn.getresponse.return_value
            response.status=200
            response.read.return_value=json.dumps(dict(status=True,extra=key,data=dict(
                available_balance=3.12345678,cash_balance=-0.01,voucher_balance=3.12345678))).encode()
            result=balance.query(a)
            self.assertEqual(connect.call_args.args,('api.moonshot.cn',))
            self.assertTrue(connect.call_args.kwargs['context'].check_hostname)
            self.assertEqual(conn.request.call_args.args,('GET','/v1/users/me/balance'))
            self.assertEqual(conn.request.call_args.kwargs['headers']['Authorization'],'Bearer '+key)
            self.assertNotIn(key,str(result))
            self.assertEqual(result['balances'],[dict(currency='CNY',available='3.12345678',cash='-0.01',voucher='3.12345678')])
            self.assertTrue(balance.summary(result,10)[1])
            self.assertFalse(balance.summary(result,0)[1])
            cny=dict(currency='CNY',total_balance='0.00',granted_balance='0',topped_up_balance='0')
            usd=dict(cny,currency='USD',total_balance='2',granted_balance='2')
            response.read.return_value=json.dumps(dict(is_available=True,balance_infos=[usd,cny])).encode()
            for suffix in ('','/v1'):
                result=balance.query(dict(a,url=core.PRESETS['DeepSeek']+suffix))
                self.assertEqual(connect.call_args.args,('api.deepseek.com',))
                self.assertEqual(conn.request.call_args.args,('GET','/user/balance'))
                self.assertEqual([v['currency'] for v in result['balances']],['CNY','USD'])
                self.assertIn('US$2.00',balance.summary(result,10)[0])
                self.assertFalse(balance.summary(result,10)[1])
                self.assertIn('¥0.00',balance.details(result))
            self.assertEqual(conn.close.call_count,3)
    def test_balance_no_forward_or_echo(self):
        a=dict(core.account(self.id),url=core.PRESETS['DeepSeek'])
        with patch('balance.http.client.HTTPSConnection') as connect:
            for url in ('https://api.deepseek.com.example','http://api.deepseek.com',
                        'https://api.deepseek.com@invalid.test','https://api.moonshot.cn/v1?x','https://custom.test'):
                self.assertEqual(balance.query(dict(a,url=url))['status'],'unsupported')
            self.assertEqual(balance.query(dict(a,enabled=False))['status'],'disabled')
            connect.assert_not_called()
            conn=connect.return_value
            response=conn.getresponse.return_value
            response.status=302
            self.assertEqual(balance.query(a)['status'],'error')
            response.read.assert_not_called()
            conn.request.assert_called_once()
            response.status=200
            for body in (key.encode(),b'{}',b'0'*65537,b'{"is_available":true,"balance_infos":[]}'):
                response.read.return_value=body
                result=balance.query(a)
                self.assertEqual(result['status'],'error')
                self.assertNotIn(key,str(result))
            conn.request.side_effect=TimeoutError(key)
            result=balance.query(a)
            self.assertEqual(result['status'],'error')
            self.assertNotIn(key,str(result))
        for value in (True,'NaN','Infinity','1e60','0.5 USD'):
            self.assertRaises(ValueError,balance.amount,value)
    def test_manual_ledger(self):
        g=core.grant(self.spec())
        core.local_run(core.claim(g,'before',[task]))
        rev=core.account(self.id)['rev']
        balance.set_manual(self.id,rev,'20')
        other=core.save(core.new('other',self.url,'mock-other-key',['fixture-a']))
        self.assertEqual(balance.get(other)['status'],'unsupported')
        job=core.claim(g,'after',[task,task])
        self.assertRaises(core.Problem,balance.set_manual,self.id,rev,'1')
        core.local_run(job)
        for _ in range(2):
            result=balance.get(self.id)
            self.assertEqual(result['status'],'estimated')
            self.assertEqual(result['balances'],[dict(currency='CNY',available='19.999280')])
            self.assertEqual(result['unpriced'],0)
            self.assertNotIn(key,str(result))
        balance.set_manual(self.id,rev,'1','USD','7.2')
        core.local_run(core.claim(g,'usd',[task,dict(task,prompt='missing')]))
        result=balance.get(self.id)
        self.assertEqual(result['balances'],[dict(currency='USD',available='0.999950')])
        self.assertEqual(result['unpriced'],1)
        self.assertIn('*',balance.summary(result,0)[0])
        self.assertIn('待核对',balance.details(result))
        balance.set_manual(self.id,rev,'0')
        self.assertEqual(balance.get(self.id)['unpriced'],0)
        self.assertTrue(balance.summary(balance.get(self.id),10)[1])
        balance.set_manual(self.id,rev,None)
        self.assertEqual(balance.get(self.id)['status'],'unsupported')
    def test_manual_identity_and_validation(self):
        a=core.account(self.id)
        rev=a['rev']
        for value in ('','-1','1e3','300.0000001','NaN',False,'1,000'):
            self.assertRaises(core.Problem,balance.set_manual,self.id,rev,value)
        self.assertRaises(core.Problem,balance.set_manual,self.id,rev,'1','USD','0')
        self.assertRaises(core.Problem,balance.set_manual,self.id,rev,'1','EUR')
        balance.set_manual(self.id,rev,'1')
        core.save(dict(a,name='renamed'),self.id)
        self.assertRaises(core.Problem,balance.set_manual,self.id,rev,'2')
        self.assertEqual(balance.get(self.id)['initial'],'1')
        core.save(dict(core.account(self.id),key='mock-other-key'),self.id)
        self.assertEqual(balance.get(self.id)['status'],'unsupported')
        core.save(dict(core.account(self.id),url=core.PRESETS['Kimi']),self.id)
        balance.set_manual(self.id,core.account(self.id)['rev'],'42')
        with patch('balance.query',return_value=dict(status='ok',balances=['official'])) as q:
            self.assertEqual(balance.get(self.id)['balances'],['official'])
            q.return_value=dict(status='error',error='timeout')
            self.assertEqual(balance.get(self.id)['provider_error'],'timeout')
            self.assertEqual(balance.get(self.id,official_only=True)['status'],'error')
        core.save(core.account(self.id),self.id,remove=True)
        self.assertIsNone(core.setting('balance:'+self.id))
    def test_balance_key_replaced(self):
        def change(a):
            core.save(dict(a,key='replacement-fixture'),self.id)
            return dict(status='ok',balances=['old'])
        with patch('balance.query',side_effect=change):
            self.assertEqual(balance.get(self.id)['status'],'changed')
    def test_vault(self):
        self.assertNotIn(key,json.dumps(core.catalog()))
        self.assertNotIn(key.encode(),(core.HOME/'lab.sqlite').read_bytes())
        self.assertRaises(core.Problem,core.save,core.account(self.id))
        core.backup(root/'backup.lab3','example-secret')
        self.assertNotIn(key.encode(),(root/'backup.lab3').read_bytes())
        self.assertRaises(core.Problem,core.restore,root/'backup.lab3','wrong-password')
        core.save(core.account(self.id),self.id,True)
        self.assertEqual(core.restore(root/'backup.lab3','example-secret'),1)
        self.assertEqual(core.restore(root/'backup.lab3','example-secret'),0)
        self.assertEqual(next(iter(core.accounts().values()))['key'],key)
    def test_migrate(self):
        v=core.Vault(core.VAULT,True)
        v.entries={m:dict(model=m,url=self.url,key='fixture-only-different') for m in ('a','b')}
        v.save()
        before=core.VAULT.read_bytes()
        self.assertEqual(core.migrate(),1)
        self.assertEqual(core.migrate(),0)
        self.assertEqual(core.VAULT.read_bytes(),before)
        self.assertEqual(core.catalog()[-1]['models'][1]['id'],'b')
    def test_model_discovery(self):
        self.assertEqual(core.refresh(self.id),dict(count=2,error=''))
        self.assertEqual(core.catalog('fixture-b')[0]['models'][0]['id'],'fixture-b')
        self.assertRaises(core.Problem,core.new,'bad','http://example.org',key)
    def test_chat_subprocess(self):
        g=core.grant(self.spec())
        j=core.submit(g,'batch',[task,task])['job_id']
        result=wait(j)
        self.assertEqual(result['summary']['state'],'completed',result)
        self.assertEqual(result['summary']['estimated_cny'],.00072)
        self.assertEqual(result['items'][0]['text'],'模拟回复 本地自检')
        self.assertRaises(core.Problem,core.submit,g,'batch',[task])
        core.results(j,ack=True)
        self.assertNotIn('text',core.results(j)['items'][0])
    def test_budget(self):
        spec=self.spec()
        reserve=worker.encode(task,spec)[1]
        g=core.grant(self.spec(f'{reserve/1e6:.6f}'))
        j=core.claim(g,'budget',[task,task])
        self.assertRaises(core.Problem,core.claim,g,'second',[task])
        core.local_run(j)
        r=core.results(j['id'])
        self.assertEqual(r['summary']['state'],'budget',r)
        self.assertEqual(len(r['items']),1)
        self.assertRaises(core.Problem,core.claim,g,'second',[task])
    def test_stop_and_expiry(self):
        g=core.grant(self.spec())
        j=core.claim(g,'abort',[task])
        core.revoke(g)
        core.local_run(j)
        self.assertEqual(core.results(j['id'])['summary']['started'],0)
        self.assertRaises(core.Problem,core.claim,g,'second',[task])
        g=core.grant(self.spec())
        core.update('UPDATE grants SET created=0')
        self.assertRaises(core.Problem,core.claim,g,'second',[task])
    def test_hold(self):
        g=core.grant(self.spec())
        j=core.claim(g,'hold',[dict(task,prompt='missing'),task])
        core.local_run(j)
        self.assertGreater(core.permits()[0]['held'],0)
        self.assertEqual(core.jobs()[0]['started'],1)
        self.assertRaises(core.Problem,core.claim,g,'second',[task])
    def test_scope(self):
        g=core.grant(self.spec())
        for p in [dict(task,model='other'),dict(task,max_tokens=21),dict(task,n=3)]:
            self.assertRaises(core.Problem,core.claim,g,'invalid',[p])
        core.save(dict(core.account(self.id),key='fixture-only-rotated'),self.id)
        self.assertRaises(core.Problem,core.claim,g,'again',[task])
    def test_remote_journal(self):
        core.put('server',dict(host='demo',user='demo',port=22,identity=''))
        g=core.grant(self.spec(linux=True))
        job=core.claim(g,'linux',[task])
        f=Fernet(job['cipher'].encode())
        stream=[]
        worker.run(job,lambda r:stream.append(f.encrypt(json.dumps(r).encode())+b'\n'),lambda:False)
        self.assertEqual(len(stream),3)
        with patch('remote.connect'),patch('remote.send',side_effect=[stream[0],b''.join(stream[1:])]):
            remote.sync(job['id'])
            self.assertGreater(core.permits()[0]['held'],0)
            remote.sync(job['id'])
            self.assertEqual(core.permits()[0]['spent'],.00036)
            self.assertEqual(len(core.results(job['id'])['items']),1)
    @patch.object(sys,'executable',str(Path(integration.__file__).resolve().parents[1]/'runtime'/'python.exe'))
    def test_codex(self):
        p=integration.codex_config_path()
        p.parent.mkdir(exist_ok=True)
        p.write_text('model="test"\n'+integration.codex_table(r'C:\Old\runtime\python.exe',r'C:\Old\app\agent.py'))
        integration.register_codex(p,lambda _:True)
        self.assertIn('model="test"',p.read_text(encoding='utf-8'))
        self.assertIn('agent.py',p.read_text(encoding='utf-8'))
        integration.register_codex(p,lambda _:True,chat=True)
        self.assertIn('"mcp-chat"',p.read_text(encoding='utf-8'))
        integration.register_codex(p,lambda _:True,chat=False)
        self.assertNotIn('"mcp-chat"',p.read_text(encoding='utf-8'))
    def test_proposal(self):
        import confirm
        spec=self.spec('0.01')
        self.assertRaises(core.Problem,confirm.prepare,self.spec(),True)
        token=confirm.prepare(spec,True)['proposal_id']
        self.assertEqual(core.permits(),[])
        self.assertRaises(core.Problem,confirm.resolve,token,'unknown')
        confirm.resolve(token,'user_declined')
        self.assertRaises(core.Problem,confirm.resolve,token,'user_approved')
        token=confirm.prepare(spec)['proposal_id']
        core.update("UPDATE proposals SET expires=0")
        self.assertRaises(core.Problem,confirm.resolve,token,'user_approved')
        token=confirm.prepare(spec)['proposal_id']
        core.save(dict(core.account(self.id),key='fixture-only-rotated'),self.id)
        self.assertRaises(core.Problem,confirm.resolve,token,'user_approved')
        self.assertEqual(core.permits(),[])
    def test_chat_mode(self):
        asyncio.run(self.chat_roundtrip())
    async def chat_roundtrip(self):
        from mcp import ClientSession,StdioServerParameters
        from mcp.client.stdio import stdio_client
        exe=Path(sys.executable).with_name('pythonw.exe')
        params=StdioServerParameters(command=str(exe),args=['-I',str(core.ROOT/'agent.py'),'mcp-chat'],env=dict(os.environ))
        async with stdio_client(params) as (r,w):
            async with ClientSession(r,w) as client:
                await client.initialize()
                async def invoke(name,**args):
                    res=await client.call_tool(name,args)
                    self.assertFalse(res.isError,res)
                    self.assertNotIn(key,str(res))
                    return res.structuredContent
                self.assertEqual((await invoke('catalog'))['approval'],'codex_chat')
                quote=await invoke('request_budget',account_id=self.id,experiment='Mock',stage='once',budget_cny='0.01',
                                 rates={'fixture-a':['2','8']},max_tokens=256,billing_test=True)
                self.assertEqual(core.permits(),[])
                args=dict(proposal_id=quote['proposal_id'],decision='user_approved')
                job=await invoke('confirm_budget',**args)
                self.assertIn('error',await invoke('confirm_budget',**args))
                self.assertEqual(wait(job['job_id'])['items'][0]['text'],'模拟回复 只回复 OK')
                self.assertEqual(core.permits()[0]['state'],'closed')
                self.assertRaises(core.Problem,core.submit,job['grant_id'],'second',[task])
                self.assertEqual(len(core.jobs()),1)
                self.assertEqual((await invoke('usage'))['rows'][0]['requests'],1)
    def test_mcp(self):
        asyncio.run(self.mcp_roundtrip())
    async def mcp_roundtrip(self):
        from mcp import ClientSession,StdioServerParameters
        from mcp.client.stdio import stdio_client
        from mcp.types import ElicitResult
        accept=False
        async def elicit(ctx,p):
            return ElicitResult(action='accept',content={'approve':accept})
        params=StdioServerParameters(command=sys.executable,args=['-I','-B',str(core.ROOT/'agent.py'),'mcp'],env=dict(os.environ))
        async with stdio_client(params) as (r,w):
            async with ClientSession(r,w,elicitation_callback=elicit) as client:
                await client.initialize()
                self.assertIn('get_balance',[t.name for t in (await client.list_tools()).tools])
                res=await client.call_tool('get_balance',{'account_id':self.id})
                self.assertEqual(res.structuredContent['status'],'unsupported')
                balance.set_manual(self.id,core.account(self.id)['rev'],'15')
                res=await client.call_tool('get_balance',{'account_id':self.id})
                self.assertEqual(res.structuredContent['status'],'estimated')
                self.assertEqual(res.structuredContent['balances'][0]['available'],'15.000000')
                self.assertNotIn(key,str(res))
                res=await client.call_tool('catalog',{})
                self.assertNotIn(key,str(res))
                auth=dict(account_id=self.id,experiment='Test',stage='fixture',budget_cny='1',rates={'fixture-a':['2','8']})
                res=await client.call_tool('request_budget',auth)
                self.assertEqual(core.permits(),[])
                accept=True
                res=await client.call_tool('request_budget',auth)
                self.assertFalse(res.isError,res)
                g=res.structuredContent['grant_id']
                res=await client.call_tool('submit_batch',dict(grant_id=g,batch_name='mcp',tasks=[task]))
                j=res.structuredContent['job_id']
                wait(j)
                res=await client.call_tool('get_result',{'job_id':j})
                self.assertEqual(res.structuredContent['items'][0]['text'],'模拟回复 本地自检')

if __name__=='__main__':unittest.main(verbosity=2)
