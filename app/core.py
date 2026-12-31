"""Account vault, immutable authorization snapshots and persistent ledger."""
import os,json,sqlite3,uuid,time,re,base64,sys,subprocess,threading
from pathlib import Path
from contextlib import contextmanager
from decimal import Decimal
from urllib.parse import urlsplit
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from labapi import Problem,dpapi,valid_profile,VAULT,Vault
import worker

ROOT=Path(__file__).resolve().parent
HOME=Path(os.environ['LOCALAPPDATA'])/'LabAPI3'
PRESETS={'Kimi':'https://api.moonshot.cn/v1','DeepSeek':'https://api.deepseek.com',
 'OpenAI':'https://api.openai.com/v1','百炼':'https://dashscope.aliyuncs.com/compatible-mode/v1',
 'Gemini':'https://generativelanguage.googleapis.com/v1beta/openai','自定义':''}
def uid(): return uuid.uuid4().hex
def pack(obj): return dpapi(json.dumps(obj,ensure_ascii=False).encode(),False)
def unpack(b): return json.loads(dpapi(b,True))
def check(cond,msg):
    if not cond: raise Problem(msg)
def stamp(ts): return time.strftime('%Y-%m-%d %H:%M:%S',time.localtime(ts))
def money(m):
    if m is None: return '待核对'
    return f'¥{m/1e6:.6f}' if 0<m<10000 else f'¥{m/1e6:,.2f}'
def clean(s):
    check(isinstance(s,str) and s.strip() and s.isprintable() and len(s)<100,'请填写简短有效的名称。')
    return s.strip()
def valid_model(m): return isinstance(m,str) and re.fullmatch(r'[a-zA-Z0-9_./:+@-]{1,300}',m)
def decimal(s):
    check(re.fullmatch(r'[0-9]{1,7}(\.[0-9]{1,6})?',str(s)) and Decimal(str(s))>0,'请输入大于零的金额或单价，最多 6 位小数。')
    return str(s)

@contextmanager
def db(write=False):
    HOME.mkdir(parents=True,exist_ok=True)
    cx=sqlite3.connect(HOME/'lab.sqlite',timeout=12)
    cx.row_factory=sqlite3.Row
    try:
        if write: cx.execute('BEGIN IMMEDIATE')
        yield cx
        cx.commit()
    finally: cx.close()
def rows(query,*args):
    with db() as c: return [dict(r) for r in c.execute(query,args)]
def one(query,*args):
    hits=rows(query,*args)
    check(hits,'记录不存在。')
    return hits[0]
def update(query,*args):
    with db(True) as c: c.execute(query,args)
def init():
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS secrets(id TEXT PRIMARY KEY, data BLOB);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v BLOB);
        CREATE TABLE IF NOT EXISTS grants(id TEXT PRIMARY KEY,account TEXT,spec BLOB,created REAL,state TEXT);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,g TEXT,created REAL,state TEXT,total INT,stop INT DEFAULT 0,
          remote BLOB,offset INT DEFAULT 0,tag TEXT, UNIQUE(g,tag));
        CREATE TABLE IF NOT EXISTS calls(job TEXT,seq INT,at REAL,account TEXT,name TEXT,experiment TEXT,stage TEXT,
        model TEXT,actual TEXT,state TEXT,inp INT,out INT,cost INT,hold INT,ms INT,target TEXT,tag TEXT,answer BLOB,details BLOB,
        PRIMARY KEY(job,seq));
        CREATE INDEX IF NOT EXISTS idx_call_date ON calls(at);
        CREATE INDEX IF NOT EXISTS idx_call_account ON calls(account,at);
        ''')
def setting(k,default=None):
    r=rows('SELECT v FROM settings WHERE k=?',k)
    return unpack(r[0]['v']) if r else default
def put(k,v): update('INSERT OR REPLACE INTO settings VALUES(?,?)',k,pack(v))
def accounts(): return {r['id']:unpack(r['data']) for r in rows('SELECT * FROM secrets ORDER BY rowid')}
def account(a): return unpack(one('SELECT data FROM secrets WHERE id=?',a)['data'])
def save_logo(id,logo,rev):
    # A display-only change must neither invalidate grants nor overwrite a
    # model refresh that completed while the chooser was open.
    with db(True) as c:
        row=c.execute('SELECT data FROM secrets WHERE id=?',(id,)).fetchone()
        check(row,'账户不存在。')
        a=unpack(row[0])
        check(a['rev']==rev,'账户已更新，请重新打开。')
        a['logo']=logo
        c.execute('UPDATE secrets SET data=? WHERE id=?',(pack(a),id))
def validate(a):
    clean(a['name'])
    valid_profile(dict(url=a['url'],key=a['key'],model='check'))
    check(len(a['key'])>=6,'Key 太短。')
    for k in ['manual','listed']:
        check(isinstance(a[k],list) and all(valid_model(m) and a['key'] not in m for m in a[k]),'请检查模型 ID。')
    check(a['key'] not in a['name'] and a['key'] not in a['url'],'名称和地址不得包含密钥。')
def new(name,url,key,models=()):
    a=dict(name=clean(name),url=url.rstrip('/'),key=key.strip(),manual=list(dict.fromkeys(models)),
           listed=[],refreshed=0,error='',enabled=True,rev=uid())
    validate(a)
    return a
def save(a,id=None,remove=False):
    validate(a)
    with db(True) as c:
        if id:
            r=c.execute('SELECT data FROM secrets WHERE id=?',(id,)).fetchone()
            check(r and unpack(r[0])['rev']==a['rev'],'账户已更新，请重新打开。')
            old=unpack(r[0])
            if remove or not a['enabled'] or any(a[k]!=old[k] for k in ('url','key','manual')):
                check(not c.execute("SELECT 1 FROM jobs j JOIN grants g ON g.id=j.g WHERE g.account=? AND j.state='running'",(id,)).fetchone(),'请先结束该账户运行中的批次。')
                c.execute("UPDATE grants SET state='closed' WHERE account=?",(id,))
            if remove or old['key']!=a['key'] or old['url']!=a['url']:
                c.execute('DELETE FROM settings WHERE k=?',('balance:'+id,))
            if remove:
                c.execute('DELETE FROM secrets WHERE id=?',(id,))
                return
            if old['key']!=a['key'] or old['url']!=a['url']: a.update(listed=[],refreshed=0,error='')
        else: id=uid()
        for r in c.execute('SELECT * FROM secrets WHERE id<>?',(id,)):
            b=unpack(r['data'])
            check((a['url'],a['key'])!=(b['url'],b['key']),'此 API 已添加，请编辑原账户。')
            check(a['name']!=b['name'],'请给不同账户设置不同的名称。')
        a=dict(a,rev=uid())
        c.execute('INSERT INTO secrets VALUES(?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',(id,pack(a)))
    return id
def merge(items):
    count=0
    with db(True) as c:
        current=[unpack(r[0]) for r in c.execute('SELECT data FROM secrets')]
        for a in items:
            validate(a)
            if any((a['url'],a['key'])==(b['url'],b['key']) for b in current): continue
            original=a['name']
            idx=2
            while any(b['name']==a['name'] for b in current):
                a['name']=original[:86]+' '+str(idx)
                idx+=1
            a['rev']=uid()
            c.execute('INSERT INTO secrets VALUES(?,?)',(uid(),pack(a)))
            current.append(a)
            count+=1
    return count
def migrate():
    group={}
    for e in Vault(VAULT).entries.values():
        group.setdefault((e['url'].rstrip('/'),e['key']),set()).add(e['model'])
    return merge([new(next((n for n,u in PRESETS.items() if u and urlsplit(u).hostname==urlsplit(url).hostname),urlsplit(url).hostname),url,key,sorted(models)) for (url,key),models in group.items()])
def password_kdf(salt):
    return Argon2id(salt=salt,length=32,iterations=3,lanes=4,memory_cost=65536)
def verify_key_password(password,record):
    from cryptography.exceptions import InvalidKey
    check(record is not None,'请先设置密钥访问密码。')
    try:
        password_kdf(bytes.fromhex(record['salt'])).verify(password.encode(),bytes.fromhex(record['hash']))
    except InvalidKey:
        raise Problem('密钥访问密码不正确。') from None
def change_key_password(current,password):
    check(len(password)>=8 and password.strip(),'请设置至少 8 位的密钥访问密码。')
    old=setting('key_password')
    if old is not None:verify_key_password(current,old)
    salt=os.urandom(16)
    record=dict(salt=salt.hex(),hash=password_kdf(salt).derive(password.encode()).hex())
    with db(True) as c:
        row=c.execute("SELECT v FROM settings WHERE k='key_password'").fetchone()
        check((unpack(row[0]) if row else None)==old,'密码已变更，请重新打开。')
        c.execute("INSERT OR REPLACE INTO settings VALUES('key_password',?)",(pack(record),))
def cipher(password,salt):
    check(len(password)>=12,'请使用至少 12 位的备份口令。')
    return Fernet(base64.urlsafe_b64encode(password_kdf(salt).derive(password.encode())))
def backup(path,password):
    salt=os.urandom(16)
    content=cipher(password,salt).encrypt(json.dumps(list(accounts().values())).encode())
    with Path(path).open('xb') as out: out.write(b'LAB3'+salt+content)
def restore(path,password):
    data=Path(path).read_bytes()
    check(data[:4]==b'LAB3','请选择 3.0 账户备份。')
    try: items=json.loads(cipher(password,data[4:20]).decrypt(data[20:]))
    except Exception: raise Problem('口令不正确或文件损坏。') from None
    return merge(items)
def refresh(id):
    a=account(id)
    check(a['enabled'],'该账户已停用。')
    try:
        code,doc=worker.request(a['url'],a['key'],'/models')
        check(code==200,'HTTP '+str(code)+'，请检查地址或 Key。')
        models=sorted({r['id'] for r in doc['data'] if valid_model(r.get('id')) and a['key'] not in r['id']})
        check(models,'平台未返回模型，请手动添加。')
        a.update(listed=models,refreshed=time.time(),error='')
    except Problem as e: a['error']=str(e)
    except Exception: a['error']='暂时无法获取模型，请检查网络或手动添加。'
    save(a,id)
    return {'count':len(a['listed']),'error':a['error']}
def models(a): return sorted(set(a['manual']+a['listed']))
def catalog(query=''):
    result=[]
    for id,a in accounts().items():
        if not a['enabled']: continue
        verified={r['model'] for r in rows("SELECT DISTINCT model FROM calls WHERE account=? AND state='ok'",id)}
        prices={}
        for item in rows('SELECT spec,created FROM grants WHERE account=? ORDER BY created DESC LIMIT 100',id):
            for k,v in unpack(item['spec'])['rates'].items():
                prices.setdefault(k,dict(cny_per_million=v,approved_at=stamp(item['created'])))
        ms=[dict(id=m,listed=m in a['listed'],previously_used=m in verified,last_estimate=prices.get(m)) for m in models(a) if query.lower() in (a['name']+' '+m).lower()]
        if ms or not query: result.append(dict(id=id,name=a['name'],url=a['url'],models=ms,refreshed=a['refreshed'],error=a['error']))
    return result

def plan(account_id,experiment,stage,budget_cny,rates,max_tokens=1024,linux=False,keep_content=False,valid_hours=24):
    a=account(account_id)
    check(a['enabled'] and isinstance(rates,dict) and 0<len(rates)<=40,'请先选择可用账户和模型。')
    check(type(max_tokens)==int and 1<=max_tokens<=131072 and type(valid_hours)==int and 1<=valid_hours<=720,'请检查输出上限和有效期。')
    prices={}
    for model,pair in rates.items():
        check(model in models(a) and isinstance(pair,list) and len(pair)==2,'模型不在目录中或缺少输入、输出价格。')
        prices[model]=list(map(decimal,pair))
    server=setting('server') if linux else None
    check(not linux or server,'请先在设置中连接 Linux。')
    return dict(account=account_id,name=a['name'],url=a['url'],rev=a['rev'],experiment=clean(experiment),
      stage=clean(stage),limit=int(Decimal(decimal(budget_cny))*1000000),rates=prices,cap=max_tokens,
      cap_key='max_completion_tokens' if urlsplit(a['url']).hostname=='api.openai.com' else 'max_tokens',
      target='Linux' if linux else 'Windows',server=server,keep=bool(keep_content),hours=valid_hours)
def explanation(s):
    target=s['target']
    if s['server']: target+=' · '+s['server']['user']+'@'+s['server']['host']+'（服务器进程会收到此账户的 Key）'
    return '\n'.join([s['experiment']+'  /  '+s['stage'],s['name']+'   '+s['url'],target,
        '本次独立额度 ¥'+str(Decimal(s['limit'])/1000000)+'，每次最多输出 '+str(s['cap'])+' Token，授权 '+str(s['hours'])+' 小时。',
        '估价（元 / 百万 Token，输入 / 输出），请核实单价：']+
        [k+'     '+p[0]+' / '+p[1] for k,p in s['rates'].items()]+[
        '按估算控制，服务商账单可能不同。'+('仅发送一次“只回复 OK”，提交后关闭额度。' if s.get('billing_test') else '授权内可连续请求。'),
        '保存完整对话。' if s['keep'] else '只记用量。回复加密暂存至领取或 24 小时。'])
def billing_task(spec):
    return dict(model=next(iter(spec['rates'])),prompt='只回复 OK')
def insert_grant(c,spec):
    g=uid()
    a=c.execute('SELECT data FROM secrets WHERE id=?',(spec['account'],)).fetchone()
    check(a and unpack(a[0])['rev']==spec['rev'],'账户信息有变化，请重新授权。')
    if spec['server']:
        server=c.execute("SELECT v FROM settings WHERE k='server'").fetchone()
        check(server and unpack(server[0])==spec['server'],'远端配置已变更，请重新授权。')
    c.execute('INSERT INTO grants VALUES(?,?,?,?,?)',(g,spec['account'],pack(spec),time.time(),'active'))
    return g
def grant(spec):
    with db(True) as c:return insert_grant(c,spec)
def totals(c,g):
    return tuple(c.execute('SELECT coalesce(sum(cost),0),coalesce(sum(hold),0) FROM calls JOIN jobs ON jobs.id=calls.job WHERE jobs.g=?',(g,)).fetchone())
def permits():
    result=[]
    with db() as c:
        for r in c.execute('SELECT * FROM grants ORDER BY created DESC'):
            s=unpack(r['spec'])
            cost,hold=totals(c,r['id'])
            expires=r['created']+s['hours']*3600
            result.append(dict(id=r['id'],name=s['name'],experiment=s['experiment'],stage=s['stage'],target=s['target'],
                models=list(s['rates']),expires=stamp(expires),state='expired' if time.time()>expires else r['state'],
                limit=s['limit']/1e6,spent=cost/1e6,held=hold/1e6,remaining=(s['limit']-cost-hold)/1e6))
    return result
def revoke(g):
    update("UPDATE grants SET state='closed' WHERE id=?",g)
    for j in rows("SELECT id FROM jobs WHERE g=? AND state='running'",g): stop(j['id'])

def claim(g,tag,tasks):
    tag=clean(tag)
    check(isinstance(tasks,list) and 1<=len(tasks)<=10000 and len(json.dumps(tasks))<32_000_000,'每批限 1–10000 条，总大小不能超过 32 MB。')
    j=uid()
    with db(True) as c:
        r=c.execute('SELECT * FROM grants WHERE id=?',(g,)).fetchone()
        check(r,'未找到对应授权。')
        s=unpack(r['spec'])
        s['expiry']=r['created']+s['hours']*3600
        check(r['state']=='active' and time.time()<s['expiry'],'授权已结束。')
        if s.get('billing_test'):
            check(tasks==[billing_task(s)],'单次验账不接受其他请求。')
            c.execute("UPDATE grants SET state='closed' WHERE id=?",(g,))
        check(not c.execute('SELECT 1 FROM jobs WHERE g=? AND tag=?',(g,tag)).fetchone(),'批次名称已存在，请查看进度，避免重复计费。')
        check(not c.execute("SELECT 1 FROM jobs WHERE g=? AND state='running'",(g,)).fetchone(),'此授权已有批次在运行。')
        spent,hold=totals(c,g)
        check(not hold,'前次调用用量未知，额度已冻结。')
        available=s['limit']-spent
        a=unpack(c.execute('SELECT data FROM secrets WHERE id=?',(s['account'],)).fetchone()[0])
        check(a['enabled'],'账户已停用。')
        try:
            for t in tasks:
                if 'id' in t: clean(t['id'])
                worker.encode(t,s)
        except Exception: raise Problem('请检查请求字段、模型及最大输出。') from None
        check(worker.encode(tasks[0],s)[1]<=available,'首条请求预留费用超过剩余额度，请缩短输入或降低最大输出。')
        remote=Fernet.generate_key().decode() if s['server'] else ''
        c.execute("INSERT INTO jobs(id,g,created,state,total,remote,tag) VALUES(?,?,?,'running',?,?,?)",(j,g,time.time(),len(tasks),pack(remote),tag))
    return dict(id=j,spec=s,available=available,key=a['key'],tasks=tasks,cipher=remote)
def jobinfo(j):
    r=one('SELECT jobs.*,grants.spec FROM jobs JOIN grants ON g=grants.id WHERE jobs.id=?',j)
    r['spec']=unpack(r['spec'])
    return r
def record(c,j,s,row,task=None):
    if 'done' in row:
        c.execute('UPDATE jobs SET state=? WHERE id=?',(row['done'],j))
        if row['done']=='review': c.execute("UPDATE grants SET state='review' WHERE id=(SELECT g FROM jobs WHERE id=?)",(j,))
        return
    answer=pack(dict(text=row['answer'],finish=row.get('finish',''))) if 'answer' in row else None
    detail=pack(task or row.get('task')) if s['keep'] else None
    c.execute('INSERT OR REPLACE INTO calls VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (j,row['seq'],row['at'],s['account'],s['name'],s['experiment'],s['stage'],row['model'],row['actual'],row['state'],row['inp'],row['out'],row['cost'],row['hold'],row['ms'],s['target'],row['tag'],answer,detail))
def local_run(job):
    j=job['id']
    def persist(row):
        with db(True) as c: record(c,j,job['spec'],row,job['tasks'][row.get('seq',0)])
    try: worker.run(job,persist,lambda:one('SELECT stop FROM jobs WHERE id=?',j)['stop'])
    except Exception: persist({'done':'review'})
def submit(g,tag,tasks):
    job=claim(g,tag,tasks)
    j=job['id']
    if job['spec']['server']:
        import remote
        remote.launch(job)
    else:
        path=HOME/(j+'.batch')
        try:
            path.write_bytes(pack(job))
            proc=subprocess.Popen([sys.executable,'-I','-B',str(ROOT/'runner.py'),j],
               stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception:
            path.unlink(missing_ok=True)
            update("UPDATE jobs SET state='failed' WHERE id=?",j)
            raise Problem('本地任务未能启动。') from None
        def monitor():
            if proc.wait()!=0:
                with db(True) as c:
                    record(c,j,job['spec'],{'done':'review'})
        threading.Thread(target=monitor,daemon=True).start()
    return {'job_id':j,'count':len(tasks)}
def stop(j):
    r=jobinfo(j)
    update('UPDATE jobs SET stop=1 WHERE id=?',j)
    if r['spec']['server'] and r['state']=='running':
        import remote
        remote.sync(j,True)
def jobs(g=''):
    return rows("""SELECT j.id,j.tag,j.g,j.created,j.total,j.state,j.stop,count(c.seq) AS started,
      count(c.cost) AS metered,sum(c.inp) AS input_tokens,sum(c.out) AS output_tokens,
      coalesce(sum(c.cost),0)/1000000.0 AS estimated_cny,coalesce(sum(c.hold),0)/1000000.0 AS held_cny
      FROM jobs j LEFT JOIN calls c ON j.id=c.job WHERE ?='' OR j.g=? GROUP BY j.id ORDER BY j.created DESC""",g,g)
def results(j,start=0,n=20,ack=False):
    r=jobinfo(j)
    if r['spec']['server'] and r['state']=='running':
        import remote
        remote.sync(j)
    out=[]
    with db(True) as c:
        for z in c.execute("SELECT * FROM calls WHERE job=? AND seq>=? AND state!='pending' ORDER BY seq LIMIT ?",(j,max(start,0),max(1,min(n,200)))):
            a=dict(z)
            a.pop('details')
            b=a.pop('answer')
            if b: a.update(unpack(b))
            out.append(a)
            if ack and not r['spec']['keep']: c.execute('UPDATE calls SET answer=NULL WHERE job=? AND seq=?',(j,z['seq']))
    return dict(summary=next(x for x in jobs(r['g']) if x['id']==j),items=out)
def expire():
    update('UPDATE calls SET answer=NULL WHERE details IS NULL AND answer IS NOT NULL AND at<?',time.time()-86400)
