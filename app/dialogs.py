import os,subprocess,sys
from pathlib import Path
from style import *
import core,balance

def message(w,t,ask=False):
    d=QMessageBox(w)
    d.setWindowTitle('LabAPI')
    d.setTextFormat(Qt.PlainText)
    d.setText(t)
    if ask:
        d.setStandardButtons(QMessageBox.Yes|QMessageBox.No)
        d.setDefaultButton(QMessageBox.No)
        d.button(QMessageBox.Yes).setText('继续')
        d.button(QMessageBox.No).setText('取消')
    else:
        d.setStandardButtons(QMessageBox.Ok)
        d.button(QMessageBox.Ok).setText('知道了')
    return d.exec()==QMessageBox.Yes
def guard(w,fn):
    try:return fn()
    except core.Problem as e:message(w,str(e))
    except FileExistsError:message(w,'文件已存在，请选择新文件名。')
    except Exception as e:message(w,'未能完成操作，请检查文件与权限。  '+type(e).__name__)

class Form(QDialog):
    def __init__(self,parent,title):
        super().__init__(parent)
        self.setWindowTitle('LabAPI')
        self.setMinimumWidth(490)
        self.header=row(label(title,23,INK,600),None)
        self.l=col(self.header,8,gap=10)
        self.l.setContentsMargins(27,25,27,24)
        self.setLayout(self.l)
    def field(self,title,w):
        self.l.addWidget(label(title,14,MUTED))
        self.l.addWidget(w)
        return w
    def note(self,text):
        n=label(text,13,MUTED)
        n.setWordWrap(True)
        self.l.addWidget(n)
    def buttons(self,text='保存'):
        self.l.addSpacing(8)
        self.l.addLayout(row(None,button('取消',self.reject),button(text,lambda:guard(self,self.save),'primary')))

class ManualBalance(Form):
    def __init__(self,parent,account_id,account,estimate,reason=''):
        super().__init__(parent,'校准余额' if estimate else '填写余额')
        self.account_id=account_id
        self.revision=account['rev']
        self.setFixedWidth(504)
        self.note(account['name']+'  ·  '+(reason or '本机预估'))
        if estimate:
            self.l.addWidget(label(balance.details(estimate),15,INK))
        self.l.addWidget(label('平台当前可用余额',14,MUTED))
        self.amount=QLineEdit()
        self.amount.setPlaceholderText('输入当前余额，最多 6 位小数')
        self.currency=QComboBox()
        self.currency.addItems(['人民币 CNY','美元 USD'])
        self.l.addLayout(row(self.amount,self.currency))
        self.rate=QLineEdit()
        self.rate.setPlaceholderText('请填写折算汇率')
        self.rate_line=box(row(label('1 美元  =',14,MUTED),self.rate,label('元人民币',14,MUTED)))
        self.l.addWidget(self.rate_line)
        self.currency.currentIndexChanged.connect(lambda i:self.rate_line.setVisible(i==1))
        self.rate_line.hide()
        if estimate and estimate['balances'][0]['currency']=='USD':
            self.currency.setCurrentIndex(1)
            self.rate.setText(estimate['cny_per_unit'])
        self.note('保存后只扣除此账户在 LabAPI 中新增的预估费用。充值、其他渠道的消费或汇率变化后，请重新填写平台余额。')
        self.note('有官方余额时优先显示官方值。这里的数值不会改变实验预算。')
        actions=row(None,button('取消',self.reject),button('保存余额',lambda:guard(self,self.save),'primary'))
        if estimate:
            clear=button('清除手填余额',lambda:guard(self,self.clear_manual),'danger')
            clear.setAutoDefault(False)
            actions.insertWidget(0,clear)
        self.l.addLayout(actions)
        self.amount.setFocus()
        for b in self.findChildren(QPushButton):
            b.setDefault(b.objectName()=='primary')
            b.setAutoDefault(b.objectName()=='primary')
    def save(self):
        balance.set_manual(self.account_id,self.revision,self.amount.text().strip(),
                           'USD' if self.currency.currentIndex() else 'CNY',self.rate.text().strip())
        self.accept()
    def clear_manual(self):
        if message(self,'清除手填余额？已记录的调用和费用会保留。',True):
            balance.set_manual(self.account_id,self.revision,None)
            self.accept()

class KeyPassword(Form):
    def __init__(self,parent,action=''):
        existing=core.setting('key_password') is not None
        self.setting=not existing or not action
        title=('修改' if existing else '设置')+'密钥访问密码' if self.setting else action
        super().__init__(parent,title)
        def secret(text):
            field=self.field(text,QLineEdit())
            field.setEchoMode(QLineEdit.Password)
            return field
        self.current=secret('当前密码' if self.setting else '密钥访问密码') if existing else None
        if self.setting:
            self.note('每次查看、复制 Key 或导出备份都需要验证。请妥善保存，忘记后无法找回。不会影响 API 调用。')
            self.new=secret('新密码（至少 8 位）')
            self.repeat=secret('再次输入新密码')
        self.error=label('',14,'#A32F2F')
        self.l.addWidget(self.error)
        self.buttons(('设置并'+action if action else '保存') if self.setting else '确认')
        for b in self.findChildren(QPushButton):
            b.setDefault(b.objectName()=='primary')
            b.setAutoDefault(b.objectName()=='primary')
    def save(self):
        password=self.current.text() if self.current is not None else ''
        try:
            if self.setting:
                core.check(self.new.text()==self.repeat.text(),'两次输入的密码不一致。')
                core.change_key_password(password,self.new.text())
            else:
                core.verify_key_password(password,core.setting('key_password'))
        except core.Problem as e:
            self.error.setText(str(e))
            if self.current is not None:
                self.current.clear()
                self.current.setFocus()
            return
        self.accept()
    def done(self,result):
        for field in self.findChildren(QLineEdit):field.clear()
        super().done(result)

def unlock(parent,action):
    return guard(parent,lambda:KeyPassword(parent,action).exec())

class Editor(Form):
    def __init__(self,w,id=None):
        super().__init__(w,'编辑 API' if id else '添加 API')
        self.id=id
        self.needs_refresh=False
        self.a=core.account(id) if id else None
        self.logo=self.a.get('logo',[]) if self.a else []
        self.logoButton=button(' 选择图标',self.pick,'link',size=14)
        self.logoButton.setIconSize(QSize(28,28))
        self.header.addWidget(self.logoButton)
        p=self.field('平台',QComboBox())
        p.addItems(list(core.PRESETS))
        self.name=self.field('账户名称',QLineEdit())
        self.url=self.field('API 地址',QLineEdit())
        self.key=self.field('API Key',QLineEdit())
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText('留空保留原密钥' if id else '粘贴平台签发的密钥')
        self.manual=self.field('手动补充模型 ID   ·   可选，逗号或换行分隔',QPlainTextEdit())
        self.manual.setMaximumHeight(64)
        self.note('只换图标不会访问平台。更换密钥后会刷新模型列表。' if id else '保存后向所填地址获取模型列表。请核对域名，只填写该平台签发的密钥。')
        if id:
            p.setCurrentText(next((k for k,v in core.PRESETS.items() if v==self.a['url']),'自定义'))
            p.setEnabled(False)
            self.name.setText(self.a['name'])
            self.url.setText(self.a['url'])
            self.url.setReadOnly(True)
            self.manual.setPlainText('\n'.join(self.a['manual']))
            self.enabled=QCheckBox('启用账户')
            self.enabled.setChecked(self.a['enabled'])
            self.l.addWidget(self.enabled)
            self.l.addWidget(button('移除账户',lambda:guard(self,self.remove),'danger'))
        else:
            def preset(k):
                self.url.setText(core.PRESETS[k])
                self.url.setReadOnly(bool(core.PRESETS[k]))
                self.name.setText(k if core.PRESETS[k] else '')
                self.key.clear()
            p.currentTextChanged.connect(preset)
            preset(p.currentText())
        self.url.textChanged.connect(self.update_logo)
        self.update_logo()
        self.buttons()
    def update_logo(self):
        icon=card_logo(dict(url=self.url.text().strip()),28,self.logo)
        self.logoButton.setIcon(QIcon(icon))
    def pick(self):
        d=LogoPicker(self,dict(url=self.url.text().strip(),logo=self.logo))
        if d.exec():
            self.logo=d.choice
            self.update_logo()
    def remove(self):
        if message(self,'从 3.0 移除此账户并关闭授权？历史账单会保留。',True):
            core.save(self.a,self.id,True)
            self.id=None
            self.accept()
    def save(self):
        models=self.manual.toPlainText().replace('，',' ').replace(',',' ').split()
        url=self.url.text().strip()
        key=self.key.text().strip() or (self.a['key'] if self.a else '')
        a=core.new(self.name.text(),url,key,models)
        a['logo']=self.logo
        if self.a:
            a.update(rev=self.a['rev'],enabled=self.enabled.isChecked(),listed=self.a['listed'],refreshed=self.a['refreshed'],error=self.a['error'])
        if url not in core.PRESETS.values() and (not self.a or self.key.text()):
            if not message(self,'确认将本账户的 Key 和后续请求发送到\n'+url+' ？',True):return
        if self.a and all(a[k]==self.a[k] for k in ('name','url','key','manual','enabled')):
            if self.logo!=self.a.get('logo',[]):
                core.save_logo(self.id,self.logo,self.a['rev'])
        else:
            self.id=core.save(a,self.id)
            self.needs_refresh=a['enabled']
        self.accept()

class Backup(Form):
    def __init__(self,w,restore):
        super().__init__(w,'恢复账户' if restore else '导出加密备份')
        self.restore=restore
        self.note('导入时自动跳过相同地址和密钥。' if restore else '仅备份账户与模型。请单独保管口令，口令丢失将无法恢复。')
        self.p=self.field('备份口令（至少 12 位）',QLineEdit())
        self.p.setEchoMode(QLineEdit.Password)
        if not restore:
            self.p2=self.field('再次输入口令',QLineEdit())
            self.p2.setEchoMode(QLineEdit.Password)
        self.buttons('选择文件' if restore else '选择保存位置')
    def save(self):
        if self.restore:
            path=QFileDialog.getOpenFileName(self,'选择备份','','LabAPI (*.lab3)')[0]
            if not path:return
            count=core.restore(path,self.p.text())
            message(self,f'已恢复 {count} 个账户。')
        else:
            core.check(self.p.text()==self.p2.text(),'两次口令不一致。')
            if not unlock(self,'导出备份'):return
            path=QFileDialog.getSaveFileName(self,'请使用新文件名','LabAPI-accounts.lab3','LabAPI (*.lab3)')[0]
            if not path:return
            core.backup(path,self.p.text())
            message(self,'已创建加密备份。')
        self.accept()

class Linux(Form):
    def __init__(self,w):
        super().__init__(w,'Linux 服务器')
        s=core.setting('server',{})
        self.host=self.field('主机名或 IP',QLineEdit(s.get('host','')))
        self.user=self.field('登录名',QLineEdit(s.get('user','')))
        self.port=self.field('SSH 端口',QSpinBox())
        self.port.setRange(1,65535)
        self.port.setValue(s.get('port',22))
        self.key=self.field('SSH 私钥路径   ·   留空使用 SSH Agent 或默认私钥',QLineEdit(s.get('identity','')))
        self.note('仅使用可信服务器。需要已验证的 known_hosts、Python 3.9+ 和 cryptography。每次远端授权会把所选 API Key 通过 SSH 交给 Linux 进程。')
        self.buttons('验证并保存')
    def save(self):
        import remote
        s=dict(host=core.clean(self.host.text()),user=core.clean(self.user.text()),port=self.port.value(),identity=self.key.text().strip())
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:remote.test(s)
        finally:QApplication.restoreOverrideCursor()
        core.put('server',s)
        self.accept()

def startup(on=None):
    import winreg
    path=r'Software\Microsoft\Windows\CurrentVersion\Run'
    exe=core.ROOT.parent/'runtime'/'pythonw.exe'
    cmd=subprocess.list2cmdline([str(exe),'-I','-B',str(core.ROOT/'start.py'),'--tray'])
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,path,0,winreg.KEY_READ if on is None else winreg.KEY_READ|winreg.KEY_SET_VALUE) as k:
        try: current=winreg.QueryValueEx(k,'LabAPI3')[0]
        except FileNotFoundError: current=''
        if on is None:return current==cmd
        if on:winreg.SetValueEx(k,'LabAPI3',0,winreg.REG_SZ,cmd)
        elif current==cmd:winreg.DeleteValue(k,'LabAPI3')
