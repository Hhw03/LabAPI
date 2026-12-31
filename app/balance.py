"""Live provider balances and per-account estimates anchored to the local ledger."""
import http.client
import json
import re
import ssl
import time
from decimal import Decimal
from urllib.parse import urlsplit

import core

# Exact origins and product paths only. Never infer the provider from an account
# label, a model ID or a suffix of a host. Both DeepSeek bases use the root path.
ENDPOINTS = {
    'https://api.deepseek.com': ('DeepSeek', '/user/balance'),
    'https://api.deepseek.com/v1': ('DeepSeek', '/user/balance'),
    'https://api.moonshot.cn/v1': ('Kimi', '/v1/users/me/balance'),
}
MAX_BODY = 65536


def amount(value):
    if type(value) not in (int, str, Decimal):
        raise ValueError()
    if isinstance(value, str) and not re.fullmatch(r'-?[0-9]{1,16}(?:\.[0-9]{1,18})?', value):
        raise ValueError()
    number = Decimal(value)
    if (not number.is_finite() or number.adjusted() > 15
            or number.as_tuple().exponent < -18 or number.as_tuple().exponent > 16):
        raise ValueError()
    return format(number, 'f')


def parse(provider, data):
    if not isinstance(data, dict) or data.get('error'):
        raise ValueError()
    if provider == 'Kimi':
        if data.get('status') is not True:
            raise ValueError()
        item = data['data']
        return [dict(currency='CNY', available=amount(item['available_balance']),
                     cash=amount(item['cash_balance']), voucher=amount(item['voucher_balance']))]
    if provider != 'DeepSeek' or type(data.get('is_available')) is not bool:
        raise ValueError()
    rows = data['balance_infos']
    if not isinstance(rows, list) or not 1 <= len(rows) <= 2:
        raise ValueError()
    result = []
    for item in rows:
        currency = item['currency']
        if currency not in ('CNY', 'USD') or any(b['currency'] == currency for b in result):
            raise ValueError()
        result.append(dict(currency=currency, available=amount(item['total_balance']),
                           cash=amount(item['topped_up_balance']), grant=amount(item['granted_balance'])))
    return sorted(result, key=lambda b:b['currency'])


def query(account):
    if not account['enabled']:
        return dict(status='disabled', error='该账户已停用。')
    endpoint = ENDPOINTS.get(account['url'])
    if not endpoint:
        return dict(status='unsupported', error='此地址未接入余额查询，请到平台核对。')
    provider, path = endpoint
    # An explicit client context avoids SSLKEYLOGFILE, keeps hostname and
    # certificate verification on, and uses no browser cookies or redirects.
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_default_certs()
        conn = http.client.HTTPSConnection(urlsplit(account['url']).hostname, timeout=8, context=ctx)
        try:
            conn.request('GET', path, headers={'Authorization':'Bearer '+account['key'],
                         'Accept':'application/json', 'Accept-Encoding':'identity'})
            res = conn.getresponse()
            code = res.status
            if code != 200:
                reason = {401:'请核对密钥',403:'无查询权限',429:'请求频繁，请稍后重试'}.get(code,'平台未返回余额')
                return dict(status='error',error=f'{reason}（HTTP {code}）。')
            raw = res.read(MAX_BODY+1)
            if len(raw)>MAX_BODY:
                raise ValueError()
            data = json.loads(raw, parse_float=Decimal)
            values = parse(provider, data)
        finally:
            conn.close()
    except (OSError, http.client.HTTPException):
        return dict(status='error', error='余额查询连接失败或超时，请稍后刷新。')
    except Exception:
        return dict(status='error', error='无法核验平台余额数据，请到平台核对。')
    result = dict(status='ok',provider=provider,checked_at=core.stamp(time.time()),balances=values)
    if provider=='DeepSeek':
        result['is_available']=data['is_available']
    return result


def _account(c, account_id, revision):
    row=c.execute('SELECT data FROM secrets WHERE id=?',(account_id,)).fetchone()
    account=core.unpack(row[0]) if row else None
    core.check(account and account['enabled'] and account['rev']==revision,'账户已更新，请重新打开。')


def set_manual(account_id, revision, value, currency='CNY', rate='1'):
    """Anchor at a job boundary, independent of remote clocks and sync delays. None clears."""
    if value is not None:
        core.check(currency in ('CNY','USD'),'请选择人民币或美元。')
        core.check(isinstance(value,str) and re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,6})?',value),
                   '请输入非负余额，最多 12 位整数、6 位小数。')
        rate='1' if currency=='CNY' else core.decimal(rate)
    with core.db(True) as c:
        _account(c,account_id,revision)
        key='balance:'+account_id
        if value is None:
            c.execute('DELETE FROM settings WHERE k=?',(key,))
            return
        running=c.execute("SELECT 1 FROM jobs j JOIN grants g ON g.id=j.g "
                          "WHERE g.account=? AND j.state='running'",(account_id,)).fetchone()
        core.check(not running,'请在该账户批次结束并同步后再填写余额，避免重复扣减。')
        # No jobs or calls are purged. Capture integer totals in the same transaction
        # as the baseline so that re-reading or refreshing cannot double-charge.
        cost,unknown=_totals(c,account_id)
        base=dict(value=value,currency=currency,rate=rate,at=time.time(),cost=cost,unknown=unknown)
        c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(key,core.pack(base)))


def _totals(c,account_id):
    return c.execute('SELECT coalesce(sum(cost),0), count(*)-count(cost) FROM calls WHERE account=?',
                     (account_id,)).fetchone()


def estimate(account_id,revision):
    with core.db() as c:
        c.execute('BEGIN')
        row=c.execute('SELECT v FROM settings WHERE k=?',('balance:'+account_id,)).fetchone()
        if not row:return None
        _account(c,account_id,revision)
        base=core.unpack(row[0])
        cost,unknown=_totals(c,account_id)
    spend=Decimal(cost-base['cost'])/1000000
    remaining=Decimal(base['value'])-spend/Decimal(base['rate'])
    return dict(status='estimated',balances=[dict(currency=base['currency'],
                available=format(remaining.quantize(Decimal('0.000001')),'f'))],
                initial=base['value'],as_of=core.stamp(base['at']),cny_per_unit=base['rate'],
                spent_cny=format(spend,'f'),unpriced=max(0,unknown-base['unknown']))


def get(account_id, revision=None, *, official_only=False):
    """Don't deliver an old key's balance after an edit, removal or disable."""
    try:
        account = core.account(account_id)
        if revision is None or revision == account['rev']:
            result = query(account)
            if not official_only and result['status'] in ('unsupported','error'):
                manual=estimate(account_id,account['rev'])
                if manual:
                    result=dict(manual,provider_error=result['error'])
            if core.account(account_id)['rev'] == account['rev']:
                return result
    except Exception:
        return dict(status='error',error='无法读取此账户，请重新选择。')
    return dict(status='changed',error='账户已更新，请重新查询。')


def display(item, field='available', compact=False):
    value = Decimal(item[field])
    symbol = '¥' if item['currency']=='CNY' else 'US$'
    if compact and 0 < abs(value) < Decimal('0.01'):
        return (symbol + format(value,'f')) if value<0 else '<' + symbol + '0.01'
    if compact:
        return symbol + format(value, ',.2f')
    digits = max(2, -value.as_tuple().exponent)
    return symbol + format(value, f',.{digits}f')


def summary(result, threshold):
    entries=result['balances']
    main=next((b for b in entries if Decimal(b['available'])>0),entries[0])
    low=main['currency']=='CNY' and threshold>0 and Decimal(main['available'])<Decimal(str(threshold))
    prefix='余额低 ' if low else '余额 '
    if result['status']=='estimated':
        low=threshold>0 and Decimal(main['available'])*Decimal(result['cny_per_unit'])<Decimal(str(threshold))
        prefix='余额低 ≈' if low else '预估余额 '
        warning=bool(result['unpriced'])
        return prefix+display(main,compact=True)+(' *' if warning else ''),low or warning,details(result)
    extra=' · 多币种' if sum(Decimal(b['available'])!=0 for b in entries)>1 else ''
    return prefix+display(main,compact=True)+extra,low,details(result)


def details(result):
    if result.get('status')=='estimated':
        item=result['balances'][0]
        lines=['预估余额    '+display(dict(item,available=format(Decimal(item['available']).normalize(),'f'))),
               '上次填写    '+display(dict(item,available=result['initial'])),
               '填写时间    '+result['as_of'],'此后预估费用    ¥'+result['spent_cny']]
        if item['currency']=='USD':lines.append('折算汇率    1 美元 = '+result['cny_per_unit']+' 元')
        if result['unpriced']:lines.append(f"* 另有 {result['unpriced']} 条费用待核对，尚未扣减。")
        return '\n'.join(lines)
    if result.get('status')!='ok':
        return result.get('error','尚未查询余额。')
    lines = []
    for entry in result['balances']:
        gift = 'grant' if 'grant' in entry else 'voucher'
        lines += ['可用余额    '+display(entry),
                  ('充值余额' if gift=='grant' else '现金余额')+'    '+display(entry,'cash'),
                  ('赠送余额' if gift=='grant' else '代金券余额')+'    '+display(entry,gift),'']
    if result.get('is_available') is False:
        lines.append('平台标记当前余额不可用于调用。')
    lines += ['查询时间    '+result['checked_at'],'同一平台账户的多把 Key 可能共享余额。']
    return '\n'.join(lines)
