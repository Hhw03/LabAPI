"""Read-only provider balances. Only validated amounts leave this module."""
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


def get(account_id, revision=None):
    """Don't deliver an old key's balance after an edit, removal or disable."""
    try:
        account = core.account(account_id)
        if revision is None or revision == account['rev']:
            result = query(account)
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
    extra=' · 多币种' if sum(Decimal(b['available'])!=0 for b in entries)>1 else ''
    return prefix+display(main,compact=True)+extra,low,details(result)


def details(result):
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
