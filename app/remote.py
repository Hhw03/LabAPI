"""SSH transport. No forwarded port, key file upload or persistent connection."""
import json,base64,time
import core
from core import Problem,check
from cryptography.fernet import Fernet

BOOT="""import json,sys
doc=json.load(sys.stdin)
exec(doc['source'])
linux_main(doc['job'])
"""
READ="""import json,sys,pathlib
j,offset,stop=json.load(sys.stdin)
p=pathlib.Path.home()/'.labapi3'/(j+'.log')
if stop:p.with_suffix('.stop').touch(mode=0o600)
with p.open('rb') as f:
 f.seek(offset)
 while f.tell()-offset<8000000:
  line=f.readline()
  if not line.endswith(b'\\n'):break
  sys.stdout.buffer.write(line)
"""
def connect(s):
    import paramiko
    cli=paramiko.SSHClient()
    cli.load_system_host_keys()
    cli.set_missing_host_key_policy(paramiko.RejectPolicy())
    cli.connect(s['host'],port=s['port'],username=s['user'],key_filename=s['identity'] or None,
                timeout=12,auth_timeout=15,banner_timeout=12,allow_agent=True)
    return cli
def send(client,program,doc):
    py=base64.b64encode(program.encode()).decode()
    inp,out,err=client.exec_command('python3 -I -c "import base64;exec(base64.b64decode(\''+py+'\'))"',timeout=60)
    inp.write(json.dumps(doc).encode())
    inp.channel.shutdown_write()
    data=out.read(64000000)
    check(out.channel.recv_exit_status()==0,'请检查 Linux 上的 python3、cryptography 与目录权限。')
    return data
def test(s):
    try:
        with connect(s) as client:
            check(send(client,"import cryptography,os; assert hasattr(os,'fork');print('ready')",{}).strip()==b'ready','Linux 环境未就绪。')
    except Exception: raise Problem('SSH 未通过。检查 known_hosts、SSH 私钥和远端 python3 / cryptography。') from None
def launch(job):
    j=job['id']
    try: cli=connect(job['spec']['server'])
    except Exception:
        core.update("UPDATE jobs SET state='failed' WHERE id=?",j)
        raise Problem('无法连接已验证的 Linux 主机，未发送请求。') from None
    try:
        with cli:
            source=(core.ROOT/'worker.py').read_text(encoding='utf-8-sig')
            check(send(cli,BOOT,dict(source=source,job=job)).strip()==b'started','启动未确认。')
    except Exception:
        raise Problem('无法确认远端状态，请同步检查，切勿重复发送。批次 '+j) from None
def sync(j,stop=False):
    r=core.jobinfo(j)
    if not r['spec']['server'] or r['state']!='running':return
    try:
        cipher=Fernet(core.unpack(r['remote']).encode())
        with connect(r['spec']['server']) as client:
            data=send(client,READ,[j,r['offset'],bool(stop or r['stop'])])
        batch=[json.loads(cipher.decrypt(line)) for line in data.splitlines()]
        with core.db(True) as c:
            if c.execute('SELECT offset FROM jobs WHERE id=?',(j,)).fetchone()[0]!=r['offset']:return
            for row in batch:core.record(c,j,r['spec'],row)
            c.execute('UPDATE jobs SET offset=offset+? WHERE id=?',(len(data),j))
    except Exception: raise Problem('远端状态待同步。断网时可能仍在计费，请勿重新提交。') from None
