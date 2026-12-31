"""Short-lived offers for the opt-in Codex chat workflow. No GUI or key material."""
import time
import core

def prepare(spec,billing_test=False):
    spec=dict(spec)
    if billing_test:
        core.check(len(spec['rates'])==1 and not spec['server'] and not spec['keep'] and spec['limit']<=10000
                   and spec['cap']<=256,'验账仅支持本机单模型、不保存对话、最多 256 Token、最多 0.01 元。')
        spec['billing_test']=True
        _,reserve=core.worker.encode(core.billing_task(spec),spec)
        core.check(reserve<=spec['limit'],'当前价格的预留超过测试额度，未提交。')
    token=core.uid()
    deadline=time.time()+600
    with core.db(True) as c:
        c.execute('CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY,expires REAL,spec BLOB)')
        c.execute('DELETE FROM proposals WHERE expires<=?',(time.time(),))
        c.execute('INSERT INTO proposals VALUES(?,?,?)',(token,deadline,core.pack(spec)))
    return dict(proposal_id=token,scope=core.explanation(spec),expires=core.stamp(deadline),
                status='awaiting_user',instructions='仅在用户明确同意此方案后调用 confirm_budget。未授权，不产生费用。')

def resolve(token,decision):
    core.check(decision in ('user_approved','user_declined'),'需要用户明确决定。')
    with core.db(True) as c:
        row=c.execute('SELECT expires,spec FROM proposals WHERE id=?',(token,)).fetchone()
        core.check(row and row['expires']>time.time(),'方案已失效或已处理。请先查询授权和批次，不能重复提交。')
        spec=core.unpack(row['spec'])
        c.execute('DELETE FROM proposals WHERE id=?',(token,))
        if decision=='user_declined':return dict(status='declined')
        g=core.insert_grant(c,spec)
    result=dict(grant_id=g,scope=core.explanation(spec))
    if spec.get('billing_test'):
        try:
            result.update(core.submit(g,'验账',[core.billing_task(spec)]))
        finally:
            core.update("UPDATE grants SET state='closed' WHERE id=? AND state='active'",g)
    return result
