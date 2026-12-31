import csv,json,os,sys,time,threading,tomllib
from pathlib import Path
from style import *
from dialogs import Editor,Backup,Linux,startup,guard,message,KeyPassword,unlock,ManualBalance
import core,integration,balance
from collections import deque

def call_status():
    if 0<=time.time()-core.setting('last',0)<120:return 'Codex 最近在线','#249875'
    try:
        cfg=tomllib.loads(integration.codex_config_path().read_text(encoding='utf-8-sig'))
        s=cfg['mcp_servers']['labapi']
        if s.get('enabled',True) and str(core.ROOT/'agent.py') in s['args']:return 'Codex 已配置',BLUE
    except Exception:pass
    return '连接 Codex',MUTED

def since_month():
    tm=time.localtime()
    return time.mktime((tm.tm_year,tm.tm_mon,1,0,0,0,0,0,-1))

def scroll(l):
    s=QScrollArea()
    s.setWidgetResizable(True)
    s.setWidget(box(l))
    s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return s

class Window(QMainWindow):
    done=Signal(str,str)
    balance_done=Signal(str,str,object)
    def __init__(self,auto_balance=True):
        super().__init__()
        self.setWindowTitle('LabAPI 3.2.0')
        self.resize(1120,712)
        self.setMinimumSize(860,580)
        self.selected=None
        self.hide_key=None
        self.clip_timer=QTimer(self)
        self.clip_timer.setSingleShot(True)
        self.clip_timer.timeout.connect(self.clear_key_clipboard)
        QApplication.instance().aboutToQuit.connect(self.clear_key_clipboard)
        self.clip_key=None
        self.active=set()
        self.auto_balance=auto_balance
        self.balance_cache={}
        self.balance_queue=deque()
        self.balance_running=set()
        self.balance_previous={}
        self.balance_dirty=False
        self.balance_threshold=core.setting('low_balance_cny',10)
        self.balance_done.connect(self.finish_balance)
        self.done.connect(self.finish)
        self.stack=QStackedWidget()
        logo=QLabel()
        logo.setPixmap(symbol('labkey',38))
        ruler=line(True)
        ruler.setFixedHeight(24)
        self.nav=[]
        header=row(logo,label('LabAPI',24,INK,600),18,ruler,18,gap=10)
        for i,title in enumerate(['我的 API','调用记录','设置']):
            b=button(title,lambda i=i:self.go(i),'nav',size=17)
            b.setCheckable(True)
            b.setFixedHeight(64)
            self.nav.append(b)
            header.addWidget(b)
            header.addSpacing(18)
        header.addStretch()
        self.dot=label('●',12,MUTED)
        self.connection=button('',lambda:self.go(2),'link')
        header.addWidget(self.dot)
        header.addWidget(self.connection)
        header.setContentsMargins(26,0,27,0)
        self.setCentralWidget(box(col(header,line(),self.stack,gap=0)))
        self.home()
        self.history()
        self.prefs=col(gap=14)
        self.stack.addWidget(scroll(self.prefs))
        self.snack=QLabel(self)
        self.snack.setTextFormat(Qt.PlainText)
        self.snack.setStyleSheet('background:#253854;color:white;padding:11px 18px;border-radius:10px')
        self.snack.setFont(font(14))
        self.hideSnack=QTimer(self)
        self.hideSnack.setSingleShot(True)
        self.hideSnack.timeout.connect(self.snack.hide)
        self.snack.hide()
        self.go(0)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(5000)
        self.last=0
        self.last_sync=0
        self.tray=None
        if self.auto_balance:QTimer.singleShot(0,self,self.check_balances)

    def check_balances(self,manual=False):
        # Recheck after a batch reaches a terminal state, even if the window
        # was in the tray for the entire run. Never send keys to custom hosts.
        ended={r['account']:r['n'] for r in core.rows(
            "SELECT g.account, count(*) AS n FROM jobs j JOIN grants g ON g.id=j.g "
            "WHERE j.state!='running' GROUP BY g.account")}
        if not manual and not self.isVisible() and ended==getattr(self,'last_ended',None):return
        self.last_ended=ended
        accounts=core.accounts()
        current={i:(a['rev'],ended.get(i,0)) for i,a in accounts.items()
                 if a['enabled'] and a['url'] in balance.ENDPOINTS}
        for i in list(self.balance_cache):
            if i not in current or self.balance_cache[i][0]!=current[i][0]:
                del self.balance_cache[i]
        for i,stamp in current.items():
            if manual or self.balance_previous.get(i)!=stamp:
                task=(i,stamp[0])
                if task not in self.balance_queue and (not manual or task not in self.balance_running):
                    self.balance_queue.append(task)
        self.balance_previous=current
        self.pump_balance()
        if manual:self.render()

    def pump_balance(self):
        while self.balance_queue and len(self.balance_running)<2:
            task=self.balance_queue[0]
            if task in self.balance_running:break
            self.balance_queue.popleft()
            i,rev=task
            if self.balance_previous.get(i,(None,))[0]!=rev:continue
            self.balance_running.add(task)
            def run(i=i,rev=rev):
                result=balance.get(i,rev,official_only=True)
                try:self.balance_done.emit(i,rev,result)
                except RuntimeError:pass  # the desktop has closed
            threading.Thread(target=run,daemon=True).start()

    def finish_balance(self,i,rev,result):
        self.balance_running.discard((i,rev))
        if self.balance_previous.get(i,(None,))[0]==rev:
            self.balance_cache[i]=(rev,result)
        self.pump_balance()
        self.balance_dirty=True
        if self.stack.currentIndex()==0 and not QApplication.activeModalWidget() and not self.hide_key:
            self.render()

    def manual_info(self,i,a):
        try:return balance.estimate(i,a['rev'])
        except core.Problem:return None
    def edit_balance(self,i,a,reason):
        self.mask_key()
        if ManualBalance(self,i,a,self.manual_info(i,a),reason).exec():
            self.render()
            self.notify('余额已更新')
    def balance_info(self,i,a):
        if not a['enabled']:return '已停用',False,''
        fallback=('可填写余额',False,'选择账户后点「填写余额」，按后续用量估算。')
        if a['url'] in balance.ENDPOINTS:
            task=(i,a['rev'])
            rev,result=self.balance_cache.get(i,(None,None))
            if task in self.balance_running or task in self.balance_queue:return '余额查询中…',False,''
            if rev!=a['rev']:return '余额待刷新',False,''
            if result['status']=='ok':return balance.summary(result,self.balance_threshold)
            fallback=('余额查询失败',True,balance.details(result))
        estimate=self.manual_info(i,a)
        if not estimate:return fallback
        text,warning,tip=balance.summary(estimate,self.balance_threshold)
        if fallback[1]:tip=fallback[2]+'\n'+tip
        return text,warning,tip
    def notify(self,t):
        self.snack.setText(t)
        self.snack.adjustSize()
        self.snack.move(max(10,(self.width()-self.snack.width())//2),self.height()-self.snack.height()-26)
        self.snack.show()
        self.snack.raise_()
        self.hideSnack.start(3000)
    def tick(self):
        if self.auto_balance:self.check_balances()
        if time.time()-self.last_sync>50:
            self.last_sync=time.time()
            core.expire()
            for r in core.rows("SELECT id FROM jobs WHERE state='running'"):
                if core.jobinfo(r['id'])['spec']['server']:
                    import remote
                    self.async_do('sync:'+r['id'],lambda j=r['id']:remote.sync(j))
        if not self.isVisible() or QApplication.activeModalWidget():return
        self.status()
        if self.stack.currentIndex()==1 and not self.table.hasFocus():self.records()
        if self.stack.currentIndex()==0:
            mark=core.one('SELECT count(*) AS n,max(at) AS t,sum(cost) AS c FROM calls')
            stamp=(mark,[a['rev'] for a in core.accounts().values()],since_month())
            if stamp!=self.last or self.balance_dirty:
                self.last=stamp
                self.render()
    def status(self):
        text,c=call_status()
        self.dot.setStyleSheet('color:'+c)
        self.connection.setText(text)
        self.connection.setStyleSheet('color:'+MUTED)
    def go(self,i):
        self.mask_key()
        for n,b in enumerate(self.nav):b.setChecked(n==i)
        self.stack.setCurrentIndex(i)
        self.status()
        if i==0:self.render()
        if i==1:self.records()
        if i==2:self.settings()
    def clear_key_clipboard(self):
        value,self.clip_key=self.clip_key,None
        cb=QApplication.clipboard()
        if value and cb.text()==value:cb.clear()
    def copy(self,text,key=False):
        if key:
            self.mask_key()
            if not unlock(self,'复制 Key'):return
        cb=QApplication.clipboard()
        if key:
            data=QMimeData()
            data.setText(text)
            data.setData('application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"',b'\x01\x00\x00\x00')
            cb.setMimeData(data)
            self.clip_key=text
            self.clip_timer.start(30000)
        else:
            cb.setText(text)
            self.clip_key=None
            self.clip_timer.stop()
        self.notify('已复制密钥，30 秒后清空剪贴板' if key else '已复制')
    def async_do(self,id,fn):
        if id in self.active:return
        self.active.add(id)
        def run():
            try:
                res=fn() or {}
                err=res.get('error','') if isinstance(res,dict) else ''
            except Exception as ex:err=str(ex) if isinstance(ex,core.Problem) else '操作未完成。'
            self.done.emit(id,err)
        threading.Thread(target=run,daemon=True).start()
    def finish(self,id,err):
        self.active.discard(id)
        if not id.startswith('sync:') or self.stack.currentIndex()==1:self.go(self.stack.currentIndex())
        if not id.startswith('sync:'): self.notify(err or ('已发送停止请求' if id=='stop' else '模型列表已刷新'))
        elif err and self.stack.currentIndex()==1:self.notify(err)
    def home(self):
        self.q=QLineEdit()
        self.q.setPlaceholderText('搜索 API 或模型')
        self.q.addAction(QIcon(symbol('search',20)),QLineEdit.LeadingPosition)
        self.q.setClearButtonEnabled(True)
        self.q.setFixedWidth(256)
        self.q.textChanged.connect(self.search)
        self.balance_button=button(' 刷新余额',lambda:self.check_balances(True),'link','refresh','查询已接入平台的账户余额')
        bar=row(label('我的 API',30,INK,600),None,self.q,self.balance_button,button(' 添加 API',self.edit,'primary','plus',size=16),gap=16)
        self.cards=row(gap=12)
        self.detail=col(gap=0)
        self.content=col(bar,self.cards,line(),gap=26)
        self.content.addLayout(self.detail,1)
        self.content.setContentsMargins(27,28,27,22)
        self.stack.addWidget(box(self.content))
        self.offset=0
        self.count=5
        self.hei=178
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if not hasattr(self,'cards'):return
        count=max(3,min(7,(self.width()-24)//190))
        hei=min(207,max(137,int(self.height()*.247)))
        if (self.count,self.hei)!=(count,hei):
            self.count=count
            self.hei=hei
            self.offset=0
            self.render()
    def search(self):
        self.offset=0
        self.render()
    def page(self,d):
        self.offset+=d
        self.render()
    def edit(self,id=None):
        def show():
            d=Editor(self,id)
            if d.exec():
                self.selected=d.id
                self.q.clear()
                self.offset=0
                self.render()
                if self.selected and d.needs_refresh:self.fetch(self.selected)
        guard(self,show)
    def fetch(self,id):
        self.async_do(id,lambda:core.refresh(id))
        self.render()
    def pick_logo(self,id):
        def choose():
            a=core.account(id)
            d=LogoPicker(self,a)
            if d.exec():
                core.save_logo(id,d.choice,a['rev'])
                self.render()
                self.notify('已更新账户图标')
        guard(self,choose)
    def choose(self,id):
        self.selected=id
        self.render()
    def mask_key(self):
        if getattr(self,'hide_key',None):
            self.hide_key()
            self.hide_key=None
    def changeEvent(self,event):
        if event.type() in (QEvent.ActivationChange,QEvent.WindowStateChange) and (not self.isActiveWindow() or self.isMinimized()):
            self.mask_key()
        super().changeEvent(event)
    def render(self):
        self.mask_key()
        self.balance_dirty=False
        clear(self.cards)
        clear(self.detail)
        acc=core.accounts()
        self.balance_button.setEnabled(not self.balance_running and not self.balance_queue and
            any(a['enabled'] and a['url'] in balance.ENDPOINTS for a in acc.values()))
        query=self.q.text().strip().casefold()
        ids=[id for id,a in acc.items() if query in ' '.join([a['name'],a['url']]+core.models(a)).casefold()]
        if not ids:
            self.cards.addStretch()
            self.detail.addStretch()
            if acc:self.detail.addLayout(row(None,label('没有匹配的账户或模型',18,MUTED),None))
            else:
                self.detail.addLayout(row(None,label('添加第一个 API',23,INK,600),None))
                self.detail.addSpacing(14)
                self.detail.addLayout(row(None,label('保存一次密钥，即可获取平台提供的模型列表。',15,MUTED),None))
                self.detail.addSpacing(24)
                actions=row(None,button('添加 API',self.edit,'primary','plus'))
                if core.VAULT.exists():actions.addWidget(button('导入旧版账户',self.migrate))
                actions.addStretch()
                self.detail.addLayout(actions)
            self.detail.addStretch(2)
            return
        if self.selected not in ids:self.selected=ids[0]
        n=self.count
        self.offset=max(0,min(self.offset,len(ids)-n))
        if ids.index(self.selected)>=self.offset+n or ids.index(self.selected)<self.offset:
            self.offset=min(max(0,len(ids)-n),ids.index(self.selected))
        prices={r['account']:core.money(r['v'] or 0)+(' *' if r['u'] else '') for r in core.rows('SELECT account,sum(cost) v,sum(cost IS NULL) u FROM calls WHERE at>=? GROUP BY account',since_month())}
        def arrow(d):
            b=button('‹' if d<0 else '›',lambda:self.choose(ids[self.offset-1 if d<0 else self.offset+n]),'link',size=24)
            b.setFixedWidth(26)
            b.setEnabled(self.offset>0 if d<0 else self.offset+n<len(ids))
            self.cards.addWidget(b)
        if len(ids)>n:arrow(-1)
        for id in ids[self.offset:self.offset+n]:
            b=Card(acc[id],prices.get(id,'¥0.00'),id==self.selected,*self.balance_info(id,acc[id]))
            b.setStyleSheet(f'QPushButton#card{{min-height:{self.hei}px;max-height:{self.hei}px;padding:0;border:0;}}')
            b.clicked.connect(lambda _,a=id:self.choose(a))
            self.cards.addWidget(b,1)
        for i in range(n-len(ids)):self.cards.addStretch(1)
        if len(ids)>n:arrow(1)
        id=self.selected
        a=acc[id]
        key=a['key']
        name=shrink(label(a['name'],26,INK,600))
        name.setToolTip(a['name'])
        title=row(name,button('换图标',lambda:self.pick_logo(id),'link',size=14),button('',lambda:self.edit(id),'glyph','edit','编辑账户'))
        if a['enabled']:
            _,_,tip=self.balance_info(id,a)
            rev,live=self.balance_cache.get(id,(None,None))
            live=live if rev==a['rev'] else None
            manual=self.manual_info(id,a)
            if live and live['status']=='ok':
                info=button('余额明细',lambda:message(self,a['name']+'\n\n'+tip),'link',size=14)
                info.setToolTip(tip)
                title.addWidget(info)
            if manual or a['url'] not in balance.ENDPOINTS or (live and live['status']=='error'):
                reason=live.get('error','官方余额可用') if live else '未接入官方余额'
                edit=button('校准余额' if manual else '填写余额',
                            lambda:guard(self,lambda:self.edit_balance(id,a,reason)),'link',size=14)
                edit.setToolTip(tip)
                title.addWidget(edit)
        def field(t,value,hidden=False):
            cap=label(t,16,'#32445D')
            cap.setFixedWidth(87)
            masked='••••••••••••'
            field=QLineEdit(masked if hidden else value)
            field.setReadOnly(True)
            field.setFont(font(16,400,True))
            field.setStyleSheet('QLineEdit{background:transparent;border:none;padding:0;}')
            field.setCursorPosition(0)
            if not hidden:field.setToolTip(value)
            inner=row(field,gap=0)
            if hidden:
                field.setFocusPolicy(Qt.NoFocus)
                field.setAttribute(Qt.WA_TransparentForMouseEvents)
                field.setContextMenuPolicy(Qt.NoContextMenu)
                timer=QTimer(field)
                timer.setSingleShot(True)
                def hide():
                    timer.stop()
                    field.setText(masked)
                    eye.setIcon(QIcon(symbol('eye',18)))
                def reveal():
                    if self.hide_key:
                        self.mask_key()
                        return
                    if not unlock(self,'查看 Key'):return
                    if self.selected!=id or not self.isVisible() or self.stack.currentIndex()!=0:return
                    from shiboken6 import isValid
                    if not isValid(field) or not field.isVisible():return
                    self.hide_key=hide
                    field.setText(value)
                    field.setCursorPosition(0)
                    eye.setIcon(QIcon(symbol('hide',18)))
                    timer.start(15000)
                timer.timeout.connect(self.mask_key)
                eye=button('',reveal,'glyph','eye','显示或隐藏密钥')
                inner.addWidget(eye)
            w=box(inner,'well')
            inner.setContentsMargins(12,1,5,1)
            w.setFixedHeight(41)
            return row(cap,w,button('',lambda:self.copy(value,hidden),'glyph','copy','复制'+t),gap=7)
        price=prices.get(id,'¥0.00')
        amount=label('本月预估',16,'#32445D')
        amount.setFixedWidth(85)
        left=col(title,field('API Key',key,True),field('API 地址',a['url']),
                 row(amount,label(price,22,INK,600),12,button('查看记录',lambda:self.show_log(a['name']),'link'),None),gap=15)
        if '*' in price:left.addWidget(label('* 部分费用待核对',13,'#96522e'))
        left.addStretch()
        ms=core.models(a)
        if query and query not in (a['name']+' '+a['url']).casefold():ms=[m for m in ms if query in m.casefold()]
        refresh=button(' 刷新' if id not in self.active else ' 获取中',lambda:self.fetch(id),'link','refresh')
        refresh.setEnabled(a['enabled'] and id not in self.active)
        tools=row(label(f'模型 ({len(ms)})',20,INK,600),None,refresh)
        right=col(tools,gap=7)
        if a['error'] or not a['enabled']: right.addWidget(label(a['error'] if a['enabled'] else '此账户已停用',13,'#98552e'))
        ml=col(gap=0)
        if not ms:ml.addWidget(label('暂无模型，可刷新列表或在编辑中手动添加。',14,MUTED))
        self.modelRows=ml
        self.batchModels=ms
        self.loaded=0
        self.listArea=scroll(ml)
        self.listArea.setMinimumHeight(90)
        self.more()
        self.listArea.verticalScrollBar().valueChanged.connect(self.scrollMore)
        right.addWidget(self.listArea,1)
        split=row(gap=27)
        split.setContentsMargins(15,0,15,0)
        split.addLayout(left,11)
        split.addWidget(line(True))
        split.addLayout(right,10)
        self.detail.addLayout(split)
    def scrollMore(self,v):
        if v>=self.listArea.verticalScrollBar().maximum()-80 and self.loaded<len(self.batchModels):self.more()
    def more(self):
        if self.loaded:self.modelRows.takeAt(self.modelRows.count()-1)
        for m in self.batchModels[self.loaded:self.loaded+50]:
            text=shrink(label(m,17,INK,400,True))
            text.setToolTip(m)
            linebox=box(row(text,button('',lambda m=m:self.copy(m),'glyph','copy','复制模型 ID')))
            linebox.setFixedHeight(49)
            self.modelRows.addWidget(linebox)
            self.modelRows.addWidget(line())
            self.loaded+=1
        self.modelRows.addStretch()

    def history(self):
        self.filter_id=None
        self.f=QLineEdit()
        self.f.setPlaceholderText('账户、模型、实验或来源')
        self.f.setClearButtonEnabled(True)
        self.f.setFixedWidth(214)
        self.period=QComboBox()
        self.period.addItems(['本月','今天','近 7 天','全部时间'])
        self.summary=label('',16,MUTED)
        self.table=QTableWidget()
        self.headers=['时间','账户','模型','实验 / 阶段','输入','输出','预估 ¥','状态','来源']
        t=self.table
        t.setColumnCount(len(self.headers))
        t.setHorizontalHeaderLabels(self.headers)
        t.setShowGrid(False)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(43)
        t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        for i,width in enumerate([118,105,155,148,77,77,100,90,86]):
            t.setColumnWidth(i,width)
            if i in (4,5,6):t.horizontalHeaderItem(i).setTextAlignment(Qt.AlignRight|Qt.AlignVCenter)
        t.horizontalHeader().setStretchLastSection(True)
        t.cellDoubleClicked.connect(self.detail_log)
        self.f.textChanged.connect(self.records)
        self.f.textEdited.connect(self.unfilter)
        self.period.currentIndexChanged.connect(self.records)
        self.pagenum=0
        self.paging=label('',13,MUTED)
        self.prev=button('上一页',lambda:self.flip(-1),'link')
        self.nxt=button('下一页',lambda:self.flip(1),'link')
        layout=col(row(label('调用记录',28,INK,600),None,self.f,self.period,button('授权与批次',self.manage),button('导出',lambda:guard(self,self.export),'primary')),
                   self.summary,t,row(label('双击查看详情',13,MUTED),None,self.paging,self.prev,self.nxt),gap=21)
        layout.setContentsMargins(26,24,26,19)
        self.stack.addWidget(box(layout))
    def flip(self,d):
        self.pagenum+=d
        self.records()
    def unfilter(self,*args):
        self.filter_id=None
        self.records()
    def show_log(self,name):
        self.filter_id=self.selected
        self.f.setText(name)
        self.period.setCurrentIndex(0)
        self.go(1)
    def records(self,*changed):
        if changed:self.pagenum=0
        today=time.localtime()
        midnight=time.mktime((today.tm_year,today.tm_mon,today.tm_mday,0,0,0,0,0,-1))
        start=[since_month(),midnight,midnight-6*86400,0][self.period.currentIndex()]
        self.where=" FROM calls WHERE at>=? AND instr(lower(name||' '||model||' '||experiment||' '||stage||' '||target||' '||tag),lower(?))>0"
        self.args=[start,self.f.text().strip()]
        if self.filter_id and self.f.text():
            self.where=' FROM calls WHERE at>=? AND account=?'
            self.args=[start,self.filter_id]
        r=core.one('SELECT count(*) n,sum(inp) i,sum(out) o,sum(cost) c,sum(cost IS NULL) u'+self.where,*self.args)
        msg=f"{r['n']:,} 次调用      输入 {r['i'] or 0:,}   ·   输出 {r['o'] or 0:,} Token      预估 {core.money(r['c'] or 0)}"
        if r['u']:msg+=f"     {r['u']} 笔待核对"
        self.summary.setText(msg)
        self.pagenum=max(0,min(self.pagenum,(r['n']-1)//100))
        self.prev.setEnabled(self.pagenum>0)
        self.nxt.setEnabled((self.pagenum+1)*100<r['n'])
        self.paging.setText(f"第 {self.pagenum+1} / {max(1,(r['n']+99)//100)} 页")
        self.data=core.rows('SELECT *'+self.where+' ORDER BY at DESC LIMIT 100 OFFSET ?',*self.args,self.pagenum*100)
        self.table.setRowCount(len(self.data))
        for i,a in enumerate(self.data):
            vals=[core.stamp(a['at'])[5:16],a['name'],a['model'],a['experiment']+' / '+a['stage'],a['inp'],a['out'],
                  f"{a['cost']/1e6:.6f}" if a['cost']!=None else None,{'ok':'成功','pending':'待确认','missing_usage':'用量缺失','uncertain':'待核对','no_text':'无文本','over_reserve':'超出预留'}.get(a['state'],a['state']),a['target']]
            for j,v in enumerate(vals):
                item=QTableWidgetItem('—' if v is None else str(v))
                item.setToolTip(item.text())
                item.setFont(font(15))
                if j in (4,5,6):item.setTextAlignment(Qt.AlignRight|Qt.AlignVCenter)
                self.table.setItem(i,j,item)
    def detail_log(self,i,j):
        a=dict(self.data[i])
        a['at']=core.stamp(a['at'])
        keep=a.pop('details')
        ans=a.pop('answer')
        d=QDialog(self)
        d.setWindowTitle('调用详情')
        d.resize(645,505)
        v=QPlainTextEdit()
        info=[a['experiment']+'  /  '+a['stage'],a['name']+'    ·    '+a['target']+'    ·    '+a['at'],
              '', '请求模型    '+a['model'],'返回模型    '+(a['actual'] or '未返回'),
              '状态    '+a['state'],'耗时    '+(str(a['ms'])+' ms' if a['ms'] is not None else '待确认'),
              '输入 Token    '+str(a['inp'] if a['inp']!=None else '未知'),
              '输出 Token    '+str(a['out'] if a['out']!=None else '未知'),
              '预估费用    '+('¥%.6f'%(a['cost']/1e6) if a['cost']!=None else '待核对'),
              '预留金额    ¥%.6f'%(a['hold']/1e6),'','批次编号    '+a['job'],'样本    '+a['tag']]
        if keep:
            info+=['','请求',json.dumps(core.unpack(keep),ensure_ascii=False,indent=2)]
            if ans:info+=['','回复',core.unpack(ans)['text']]
        v.setPlainText('\n'.join(info))
        v.setReadOnly(True)
        d.setLayout(col(v))
        d.exec()
    def export(self):
        path=QFileDialog.getSaveFileName(self,'导出调用明细','LabAPI.csv','CSV (*.csv)')[0]
        if not path:return
        def clean(v):
            if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')):return "'"+v
            return v
        with open(path,'w',encoding='utf-8-sig',newline='') as f,core.db() as c:
            w=csv.writer(f)
            q=c.execute('SELECT at,name,experiment,stage,target,model,actual,inp,out,cost/1e6 estimated_cny,hold/1e6 held_cny,state,ms,job,seq,tag'+self.where+' ORDER BY at DESC',self.args)
            w.writerow([a[0] for a in q.description])
            for r in q:w.writerow([core.stamp(r[0])]+[clean(v) for v in r[1:]])
        self.notify('已导出当前筛选范围')
    def manage(self):
        d=QDialog(self)
        d.setWindowTitle('授权与批次')
        d.resize(765,490)
        g=col(gap=14)
        def fill():
            clear(g)
            grants=core.permits()
            if not grants:g.addWidget(label('尚无授权。在 Codex 中选定模型与预算即可申请。',15,MUTED))
            for a in grants:
                def end(id=a['id']):
                    if message(d,'结束此授权并停止后续请求？已发送的请求可能仍会计费。',True):
                        guard(d,lambda:core.revoke(id))
                        fill()
                name=f"{a['experiment']} / {a['stage']}    ·    {a['name']}    ·    {a['target']}"
                g.addLayout(row(label(name,17),None,button('结束授权',end,'danger') if a['state']=='active' else label(a['state'],13,MUTED)))
                g.addWidget(label(f"预估 ¥{a['spent']:.4f}    冻结 ¥{a['held']:.4f}    额度 ¥{a['limit']}     截止 {a['expires']}",14,MUTED))
                g.addWidget(label(' · '.join(a['models']),14,BLUE))
                for j in core.jobs(a['id']):
                    g.addLayout(row(label(f"{j['tag']}    {j['started']} / {j['total']}     {j['state']}",14),None,
                     button('停止',lambda j=j:self.async_do('stop',lambda:core.stop(j['id'])),'danger') if j['state']=='running' else 0))
                g.addWidget(line())
            g.addStretch()
        fill()
        frame=col(scroll(g),row(None,button('刷新',fill),button('关闭',d.accept,'primary')))
        frame.setContentsMargins(24,22,24,20)
        d.setLayout(frame)
        d.exec()
    def migrate(self):
        if message(self,'导入 2.x 中的已保存账户和模型？旧密钥库保持原样，重复的地址与 Key 会合并。',True):
            def run():
                count=core.migrate()
                self.go(0)
                self.notify(f'新增 {count} 个账户，旧版保持不变')
            guard(self,run)
    def settings(self):
        clear(self.prefs)
        self.prefs.setContentsMargins(35,25,35,25)
        self.prefs.addWidget(label('设置',28,INK,600))
        def section(name,sub,*btns):
            desc=label(sub,15,MUTED)
            desc.setWordWrap(True)
            controls=row(col(label(name,17,INK,600),desc,gap=5),*btns)
            controls.setStretch(0,1)
            self.prefs.addLayout(controls)
            self.prefs.addWidget(line())
        def register(chat=False):
            def do():
                if chat and not message(self,'允许 Codex 在对话中转达你的预算决定？LabAPI 无法核验聊天原文。请仅对可信的 Codex 连接启用。',True):return
                msg=integration.register_codex(integration.codex_config_path(),lambda path:message(self,'更新 Codex 的 LabAPI 连接？\n'+path+'\n保留配置备份，已有对话不会自动切换。',True),chat=chat)
                self.settings()
                message(self,msg)
            guard(self,do)
        section('连接 Codex','选择授权方式。对话确认由 Codex 转达决定，表单确认需要客户端支持。',button('复制配置',lambda:self.copy(integration.snippets()['Codex  /  config.toml']),'link'),button('表单确认',register),button('对话确认',lambda:register(True)))
        server=core.setting('server')
        section('Linux 服务器',server['user']+'@'+server['host'] if server else '独立运行已授权的批次，重新联网时同步明细。',button('配置 SSH',lambda: self.settings() if Linux(self).exec() else None))
        def password():
            if KeyPassword(self).exec():
                self.settings()
                self.notify('密钥访问密码已保存')
        title='修改密码' if core.setting('key_password') is not None else '设置密码'
        section('密钥访问密码','查看、复制 Key 和导出备份时逐次验证。API 调用不受影响。',button(title,lambda:guard(self,password)))
        def threshold():
            value,ok=QInputDialog.getDouble(self,'低余额提醒','人民币可用余额低于以下金额时，在首页标记（0 表示关闭）',self.balance_threshold,0,1000000,2)
            if ok:
                core.put('low_balance_cny',value)
                self.balance_threshold=value
                self.settings()
        section('低余额提醒','按人民币金额提醒，手填美元按所填汇率折算。',button(f'¥{self.balance_threshold:,.2f}' if self.balance_threshold else '已关闭',lambda:guard(self,threshold)))
        section('密钥与备份','密钥由当前 Windows 账户加密保护。',button('导入 2.x',self.migrate,'link'),button('恢复账户',lambda:Backup(self,True).exec()),button('加密备份',lambda:Backup(self,False).exec()))
        try:on=startup()
        except OSError:on=False
        def toggle():
            guard(self,lambda:startup(not on))
            self.settings()
        section('登录后在后台启动','关闭窗口时保留托盘图标。已启动的批次可以独立执行。',button('已开启 · 关闭' if on else '开启',toggle))
        section('账单与隐私','按授权单价估算人民币费用。默认只记用量，临时回复领取后或 24 小时后清理。',button('授权与批次',self.manage))
        section('LabAPI   3.2.0','更新后请先退出应用，再双击桌面快捷方式。',button('使用说明',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(core.ROOT.parent/'使用说明.txt'))),'link'),button('退出应用',QApplication.quit))
        self.prefs.addStretch()
    def showup(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
    def closeEvent(self,e):
        self.mask_key()
        if self.tray:
            e.ignore()
            self.hide()
        else:e.accept()

def main(mark):
    app=QApplication(sys.argv)
    theme(app)
    core.init()
    lock=QLockFile(str(core.HOME/'desktop.lock'))
    if not lock.tryLock(0):
        (core.HOME/'show').touch()
        return 0
    core.expire()
    w=Window()
    wake=QTimer()
    def poll():
        path=core.HOME/'show'
        if path.exists():
            path.unlink(missing_ok=True)
            w.showup()
    wake.timeout.connect(poll)
    wake.start(450)
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray=QSystemTrayIcon(app.windowIcon(),w)
        menu=QMenu(w)
        menu.addAction('打开 LabAPI',w.showup)
        menu.addAction('退出',app.quit)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda why:w.showup() if why==QSystemTrayIcon.Trigger else None)
        tray.setToolTip('LabAPI 3.2.0')
        tray.show()
        w.tray=tray
    if '--tray' not in sys.argv or not w.tray:w.show()
    mark('ready')
    return app.exec()
