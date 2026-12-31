"""Shared inference loop. Also executed in memory on trusted Linux hosts."""
import os, sys, json, time, http.client, math
from urllib.parse import urlsplit
from decimal import Decimal, ROUND_CEILING

def cost(price, n, m):
    # integer micro-CNY; price is decimal CNY/million tokens
    return int((Decimal(price[0])*n + Decimal(price[1])*m).to_integral_value(rounding=ROUND_CEILING))

def request(url, key, path, payload=None):
    u=urlsplit(url)
    if u.scheme!='https' or u.username is not None or not u.hostname:
        raise ValueError()
    if os.name=='nt':
        from labapi import provider_connection
        conn=provider_connection(u)
    else:
        conn=http.client.HTTPSConnection(u.hostname,u.port,timeout=180)
    try:
        if payload is None: conn.timeout=18
        conn.request("GET" if payload is None else "POST", u.path.rstrip('/')+path,
                     body=payload, headers={"Authorization":"Bearer "+key,
                     "Content-Type":"application/json","Accept-Encoding":"identity","User-Agent":"LabAPI/3.0"})
        res=conn.getresponse()
        if not 200<=res.status<300: return res.status,{}
        data=res.read(8388609)
        if len(data)>8388608: raise ValueError()
        return res.status,json.loads(data)
    finally:
        conn.close()

def encode(task, spec):
    # Text-only requests. One completion. Reject extra vendor fields and tools.
    if set(task)-{'id','model','prompt','system','max_tokens','temperature','top_p','seed','json_mode','messages'}:
        raise ValueError()
    model=task['model']
    if model not in spec['rates']: raise ValueError()
    cap=task.get('max_tokens',spec['cap'])
    if type(cap)!=int or not 1<=cap<=spec['cap']: raise ValueError()
    if 'messages' in task:
        if 'prompt' in task or 'system' in task: raise ValueError()
        messages=task['messages']
    else:
        messages=[{'role':'user','content':task['prompt']}]
        if task.get('system'): messages.insert(0,{'role':'system','content':task['system']})
    if not isinstance(messages,list) or not 1<=len(messages)<=100: raise ValueError()
    for msg in messages:
        if set(msg)!={'role','content'} or msg['role'] not in ['system','user','assistant'] or not isinstance(msg['content'],str):
            raise ValueError()
    payload={'model':model,'messages':messages,spec.get('cap_key','max_tokens'):cap}
    for k in ('temperature','top_p','seed'):
        if k in task:
            x=task[k]
            if type(x) not in (int,float) or not math.isfinite(x): raise ValueError()
            if k=='seed' and type(x)!=int: raise ValueError()
            if k!='seed' and not 0<=x<=(1 if k=='top_p' else 2): raise ValueError()
            payload[k]=x
    if task.get('json_mode'): payload['response_format']={'type':'json_object'}
    blob=json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode()
    if len(blob)>1024*1024: raise ValueError()
    reserve=cost(spec['rates'][model],len(blob)+256+32*len(messages),cap)
    return blob,reserve

def run(job, write, stopped):
    spec=job['spec']
    remaining=job['available']
    status='completed'
    for idx,task in enumerate(job['tasks']):
        if stopped() or time.time()>=spec['expiry']:
            status='stopped'
            break
        payload,reserve=encode(task,spec)
        if reserve>remaining:
            status='budget'
            break
        row=dict(seq=idx,tag=task.get('id',str(idx)),at=time.time(),model=task['model'],
                 state='pending',hold=reserve,cost=None,inp=None,out=None,actual='',ms=None)
        write(dict(row))
        t=time.monotonic()
        try:
            http,doc=request(spec['url'],job['key'],'/chat/completions',payload)
            row['state']='HTTP '+str(http) if http!=200 else 'missing_usage'
            usage=doc.get('usage') or {}
            n,m=usage.get('prompt_tokens'),usage.get('completion_tokens')
            if http==200:
                row['actual']=str(doc.get('model',''))[:300].replace(job['key'],'[hidden]')
                choices=doc.get('choices') or []
                if choices:
                    ans=choices[0].get('message',{}).get('content')
                    if isinstance(ans,str):
                        row['answer']=ans.replace(job['key'],'[hidden]')
                    row['finish']=str(choices[0].get('finish_reason',''))[:40]
                if type(n)==type(m)==int and min(n,m)>=0 and max(n,m)<10**10:
                    amount=cost(spec['rates'][task['model']],n,m)
                    row.update(state='ok' if 'answer' in row else 'no_text',inp=n,out=m,cost=amount,hold=0)
                    remaining-=amount
                    if amount>reserve: row['state']='over_reserve'
        except Exception:
            row['state']='uncertain'
        row['ms']=round(1000*(time.monotonic()-t))
        if spec['keep']: row['task']=task
        write(row)
        if row['state']!='ok':
            status='review'
            break
    write(dict(done=status))

def linux_main(job):
    # The only remote artifacts are an authenticated encrypted journal and optional stop flag.
    import resource
    from pathlib import Path
    from cryptography.fernet import Fernet
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    folder=Path.home()/'.labapi3'
    folder.mkdir(mode=0o700,exist_ok=True)
    if folder.is_symlink() or folder.stat().st_uid!=os.getuid() or folder.stat().st_mode & 0o077:
        raise PermissionError()
    cipher=Fernet(job['cipher'].encode())
    log=folder/(job['id']+'.log')
    stop=log.with_suffix('.stop')
    f=log.open('xb')
    def write(row):
        f.write(cipher.encrypt(json.dumps(row,ensure_ascii=False).encode())+b'\n')
        f.flush()
        os.fsync(f.fileno())
    import signal
    signal.signal(signal.SIGHUP,signal.SIG_IGN)
    if os.fork():
        print('started',flush=True)
        return
    os.setsid()
    if os.fork(): os._exit(0)
    fd=os.open(os.devnull,os.O_RDWR)
    for i in range(3): os.dup2(fd,i)
    try: run(job,write,stop.exists)
    except Exception: write({'done':'review'})
    finally: f.close()
