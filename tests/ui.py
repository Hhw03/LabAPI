import tempfile,sys,os
from pathlib import Path
tmp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(LOCALAPPDATA=tmp.name,CODEX_HOME=tmp.name,QT_QPA_PLATFORM='offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from desktop import *
errors=[]
sys.excepthook=lambda kind,x,tb:errors.append((kind.__name__,str(x)))
app=QApplication([])
theme(app)
core.init()
w=Window(auto_balance=False)
w.show()
app.processEvents()
def click(t):
    next(b for b in w.findChildren(QPushButton) if b.isVisible() and b.toolTip()==t).click()
    app.processEvents()
for i in range(7):
    form=Editor(w)
    form.name.setText('test-'+str(i))
    form.key.setText('fixture-only-mocked-00001'+str(i))
    form.manual.setPlainText('test-model-'+str(i))
    form.save()
    assert form.result()
w.render()
app.processEvents()
assert len(core.catalog())==7
picker=LogoPicker(w,core.account(w.selected))
picker.show()
app.processEvents()
assert len(picker.tiles)==20 and len(picker.swatches)==8
icons=set()
for k,b in picker.tiles.items():
    b.click()
    for c,swatch in picker.swatches.items():
        swatch.click()
        assert picker.choice==[k,c] and not picker.preview.pixmap().isNull()
        pix=picker.preview.pixmap().toImage()
        icons.add(bytes(pix.constBits()))
assert len(icons)==160
picker.select('')
assert not picker.choice
picker.select('热气球')
picker.tint('石墨')
picker.accept()
account=core.account(w.selected)
edit=Editor(w,w.selected)
def apply_mark():
    d=app.activeModalWidget()
    d.tiles['热气球'].click()
    d.swatches['石墨'].click()
    d.accept()
QTimer.singleShot(0,apply_mark)
edit.logoButton.click()
assert edit.logo==picker.choice
edit.save()
assert edit.result() and not edit.needs_refresh
assert core.account(w.selected)==dict(account,logo=picker.choice)
assert core.account(w.selected)['logo']==picker.choice
assert core.account(w.selected)['key']==account['key']
assert automatic_logo('https://api.deepseek.com/v1')==('deep',None)
assert automatic_logo('https://api.deepseek.com.example/v1')[0]!='deep'
for name in [*MARKS,'deep','open','labkey']:
    im=symbol(name,50).toImage()
    assert not im.isNull()
    if name=='labkey':continue
    for i in range(im.width()):
        assert all(not im.pixelColor(x,y).alpha() for x,y in [(i,0),(0,i),(i,im.height()-1),(im.width()-1,i)]),name
print('PASS 160 distinct icons, margins, editor and offline save')
w.q.setText('test-model-6')
app.processEvents()
assert core.account(w.selected)['name']=='test-6'
def enter_password(password,new=None):
    def enter():
        dialog=app.activeModalWidget()
        try:
            assert isinstance(dialog,KeyPassword)
            if dialog.current is not None:dialog.current.setText(password)
            if new:
                dialog.new.setText(new)
                dialog.repeat.setText(new)
            dialog.save()
        finally:
            if dialog.isVisible():dialog.reject()
    QTimer.singleShot(0,enter)
app.clipboard().setText('untouched')
QTimer.singleShot(0,lambda:app.activeModalWidget().reject())
click('复制API Key')
assert core.setting('key_password') is None and app.clipboard().text()=='untouched'
enter_password('','fixture-password')
click('显示或隐藏密钥')
assert core.setting('key_password') and 'fixture-password' not in str(core.setting('key_password'))
assert any(q.text()=='fixture-only-mocked-000016' and q.isVisible() for q in w.findChildren(QLineEdit))
click('显示或隐藏密钥')
enter_password('wrong')
click('显示或隐藏密钥')
assert all(q.text()!='fixture-only-mocked-000016' for q in w.findChildren(QLineEdit) if q.isVisible())
enter_password('fixture-password')
click('显示或隐藏密钥')
assert any(q.text()=='fixture-only-mocked-000016' and q.isVisible() for q in w.findChildren(QLineEdit))
enter_password('wrong')
click('复制API Key')
assert app.clipboard().text()=='untouched' and not w.hide_key
enter_password('wrong','new-password')
assert not KeyPassword(w).exec()
enter_password('fixture-password','new-password')
assert KeyPassword(w).exec()
enter_password('fixture-password')
click('复制API Key')
assert app.clipboard().text()=='untouched'
enter_password('new-password')
click('复制API Key')
assert app.clipboard().text()=='fixture-only-mocked-000016'
assert not Editor(w,w.selected).key.text()
print('PASS per-action password, cancellation, rotation, failed copy and empty editor')
click('复制模型 ID')
assert app.clipboard().text()=='test-model-6'
w.q.clear()
for b in w.findChildren(Card):
    if b.isVisible():assert b.height()>=130
w.go(1)
w.go(2)
w.go(0)
app.processEvents()
assert not errors,errors
print('PASS form, filtering, masking, copy key/model, cards, navigation')
w.close()
from unittest.mock import patch
sys.excepthook=sys.__excepthook__
def drain():
    end=time.monotonic()+5
    app.processEvents()
    while w.balance_running or w.balance_queue:
        assert time.monotonic()<end
        time.sleep(.01)
        app.processEvents()
acct=core.save(core.new('Balance',core.PRESETS['Kimi'],'mock-balance-fixture',['model-a']))
mock=dict(status='ok',balances=[dict(currency='CNY',available='2.55',cash='2.55',voucher='0')],checked_at='test')
with patch('balance.get',return_value=mock) as get:
    w=Window()
    w.timer.stop()
    w.show()
    drain()
    count=sum(a['url'] in balance.ENDPOINTS for a in core.accounts().values())
    assert get.call_count==count and w.balance_info(acct,core.account(acct))[1]
    g=core.grant(core.plan(acct,'offline','first','2',{'model-a':['1','2']}))
    j=core.claim(g,'first',[dict(model='model-a',prompt='offline')])['id']
    w.check_balances()
    assert get.call_count==count
    core.update("UPDATE jobs SET state='completed' WHERE id=?",j)
    w.hide()
    w.check_balances()
    drain()
    assert get.call_count==count+1 and get.call_args.args[0]==acct
    w.show()
    get.return_value=dict(status='error',error='timeout')
    w.balance_button.click()
    drain()
    assert get.call_count==2*count+1
    assert w.balance_info(acct,core.account(acct))==('余额查询失败',True,'timeout')
    assert w.balance_info(acct,dict(core.account(acct),rev='changed'))[0]=='余额待刷新'
    w.close()
print('PASS balance startup, tray batch completion, manual refresh, failures and stale data')
manual_id=core.save(core.new('Manual','https://example.org/v1','test-only-manual',['test']))
w=Window(auto_balance=False)
w.resize(860,580)
w.show()
w.choose(manual_id)
app.processEvents()
def edit_balance(title,usd):
    def fill():
        d=app.activeModalWidget()
        try:
            assert isinstance(d,ManualBalance)
            d.currency.setCurrentIndex(int(usd))
            assert d.rate.isVisible()==usd
            if usd:d.rate.setText('7.2')
            d.amount.setText('12.34')
            d.save()
        finally:
            if d.isVisible():d.reject()
    QTimer.singleShot(0,fill)
    next(b for b in w.findChildren(QPushButton) if b.isVisible() and b.text()==title).click()
    app.processEvents()
edit_balance('填写余额',False)
assert '预估余额 ¥12.34' in w.balance_info(manual_id,core.account(manual_id))[0]
edit_balance('校准余额',True)
assert 'US$12.34' in w.balance_info(manual_id,core.account(manual_id))[0]
assert not w.balance_info(manual_id,core.account(manual_id))[1]
w.close()
print('PASS manual CNY and USD balance entry and calibration')
