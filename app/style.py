"""LabAPI 3 · light desktop components"""
from PySide6.QtWidgets import *
from PySide6.QtGui import *
from PySide6.QtCore import *
from PySide6.QtSvg import QSvgRenderer
from brand import LOGOS

INK='#111B2C'
BLUE='#124693'
MUTED='#3E5068'
LINE='#e1e7ee'
C='Microsoft YaHei UI'
def font(px=15,weight=400,mono=False):
    f=QFont()
    # Use static Windows faces. Some DirectWrite builds resolve the variable
    # Geist family to the thinnest instance even when a normal weight is set.
    f.setFamilies(['Consolas' if mono else 'Segoe UI',C,'Microsoft YaHei'])
    f.setPixelSize(px)
    f.setWeight(QFont.Weight(weight))
    return f

def theme(app):
    app.setStyle('Fusion')
    if app.platformName()=='offscreen':
        for filename in ['msyh.ttc','msyhbd.ttc','segoeui.ttf','seguisb.ttf','segoeuib.ttf','consola.ttf']:
            QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+filename)
    app.setFont(font(16))
    p=app.palette()
    for role,value in [('Window','#ffffff'),('Base','#ffffff'),('Button','#f3f6fa'),('WindowText',INK),('Text',INK),('ButtonText',INK),('Highlight','#dcecff'),('HighlightedText',INK),('PlaceholderText','#8591a1')]:
        p.setColor(getattr(QPalette,role),QColor(value))
    app.setPalette(p)
    app.setStyleSheet("""
    QDialog,QMainWindow,QMenu{background:white;}
    QLineEdit,QPlainTextEdit,QComboBox,QSpinBox,QTableWidget{color:#111B2C;}
    QToolTip{background:#23354e;color:white;border:0;padding:6px;}
    QLineEdit,QComboBox,QPlainTextEdit,QSpinBox{border:1px solid #dce2eb;background:#f9fbfd;padding:7px 11px;border-radius:9px;min-height:23px;}
    QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus{border-color:#6598e5;background:white;}
    QAbstractItemView{outline:none;selection-background-color:#e8f1ff;selection-color:#172c48;}
    QPushButton{border-radius:9px;padding:6px 14px;min-height:26px;color:#354256;background:#f1f5fa;}
    QPushButton:hover{background:#e3ecf8;}
    QPushButton:disabled{color:#91a0b4;}
    QPushButton:focus{border:1px solid #669af0;}
    QPushButton#primary{background:#154997;color:white;padding:7px 19px;border-radius:11px;}
    QPushButton#primary:hover{background:#103a7d;}
    QPushButton#link,QPushButton#danger,QPushButton#glyph{background:transparent;color:#154eaa;padding:4px 7px;}
    QPushButton#danger{color:#a53d33;}
    QPushButton#link:hover,QPushButton#glyph:hover,QPushButton#danger:hover{background:#edf4fd;}
    QPushButton#nav{background:transparent;min-height:61px;border:0;border-radius:0;color:#3d4755;padding:0 4px;border-bottom:3px solid transparent;}
    QPushButton#nav:checked{color:#0b57d0;border-bottom-color:#0b57d0;}
    QPushButton#nav:hover{color:#0b57d0;}
    QFrame#well{background:#f4f7fa;border-radius:9px;}
    QCheckBox{spacing:8px;padding:5px 0;}
    QCheckBox::indicator{width:17px;height:17px;}
    QScrollArea,QTableWidget{border:none;background:white;}
    QTableWidget::item{padding:0 7px;border-bottom:1px solid #edf0f4;}
    QHeaderView::section{background:#f4f7fb;color:#33455E;border:none;padding:9px 8px;}
    QScrollBar:vertical{background:transparent;width:8px;}
    QScrollBar:horizontal{background:transparent;height:8px;}
    QScrollBar::handle{background:#d5deea;border-radius:4px;min-height:24px;min-width:24px;}
    QScrollBar::add-line,QScrollBar::sub-line{height:0;width:0;}
    QScrollBar::add-page,QScrollBar::sub-page{background:transparent;}
    QMenu{border:1px solid #dfE6ef;padding:6px;}
    QMenu::item{padding:7px 18px;}
    QMenu::item:selected{background:#eef4fd;}
    """)
    app.setWindowIcon(QIcon(symbol('labkey',128)))

paths={
 'copy':'<rect x="8" y="7" width="12" height="14" rx="2"/><path d="M15 4V3H5Q3 3 3 5V16H5"/>',
 'eye':'<path d="M2 12Q12 -3 22 12Q12 27 2 12Z"/><circle cx="12" cy="12" r="3.3"/>',
 'hide':'<path d="M3 3L21 21M2 12Q5 8 7 8M10 5Q17 4 22 12L19 16M3 13Q9 21 16 18"/>',
 'search':'<circle cx="10" cy="10" r="7"/><path d="M15 15L21 21"/>',
 'refresh':'<path d="M3 11A9 9 0 0 1 20 8M20 3V9H14M21 13A9 9 0 0 1 4 16M4 21V15H10"/>',
 'plus':'<path d="M4 12H20M12 4V20"/>',
 'edit':'<path d="M4 16L17 3L21 7L8 20L3 21ZM14 6L18 10"/>',
 'graph':'<g stroke="#1464de" stroke-width="2.2" fill="white"><path d="M4 19L12 4L20 19"/><circle cx="4" cy="19" r="2.3"/><circle cx="20" cy="19" r="2.3"/><circle cx="12" cy="4" r="2.3"/></g>',
 'kimi':'<path fill="#0a1019" stroke="none" d="M2 5H7V12L12 5H18L12 13L19 22H13L7 14V22H2Z"/><path fill="#1666e4" stroke="none" d="M19 0Q20 4 24 4Q20 5 19 9Q18 5 14 4Q18 4 19 0"/>',
 'cloud':'<path stroke="#7956db" stroke-width="2.1" d="M7 19H18A4.9 4.9 0 0 0 18.5 9.2A6.8 6.8 0 0 0 5 10A4.6 4.6 0 0 0 7 19Z"/>',
 'spark':'<path fill="#3967ba" stroke="none" d="M12 0Q13 11 24 12Q13 13 12 24Q11 13 0 12Q11 11 12 0Z"/>'
}
def symbol(name,size,color=MUTED):
    svg=LOGOS[name] if name in LOGOS else f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">{paths[name]}</svg>'
    if name in MARKS:
        svg=svg.replace('viewBox="0 0 24 24"','viewBox="-0.75 -0.75 25.5 25.5"')
    image=QPixmap(size*2,size*2)
    image.fill(Qt.transparent)
    image.setDevicePixelRatio(2)
    painter=QPainter(image)
    QSvgRenderer(svg.encode()).render(painter,QRectF(0,0,size,size))
    painter.end()
    return image
def label(t,size=15,color=INK,weight=400,mono=False):
    w=QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setText(t)
    w.setFont(font(size,weight,mono))
    w.setStyleSheet('color:'+color+';background:transparent;')
    return w
def button(t,cb,kind='',icon='',tip='',size=15):
    b=QPushButton(t)
    b.setCursor(Qt.PointingHandCursor)
    b.setFont(font(size,600 if kind in ('nav','primary') else 400))
    b.setObjectName(kind)
    if kind=='glyph':b.setFixedWidth(35)
    b.clicked.connect(lambda checked=False:cb())
    if icon:
        b.setIcon(QIcon(symbol(icon,19,'#ffffff' if kind=='primary' else MUTED)))
        b.setIconSize(QSize(19,19))
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    return b
def line(vertical=False):
    w=QFrame()
    w.setStyleSheet('background:'+LINE)
    if vertical:w.setFixedWidth(1)
    else:w.setFixedHeight(1)
    return w
def layout(vertical,*items,gap=10):
    l=QVBoxLayout() if vertical else QHBoxLayout()
    l.setContentsMargins(0,0,0,0)
    l.setSpacing(gap)
    for it in items:
        if it is None:l.addStretch(1)
        elif isinstance(it,int):l.addSpacing(it)
        elif isinstance(it,QLayout):l.addLayout(it)
        else:l.addWidget(it)
    return l
def row(*items,gap=10):return layout(False,*items,gap=gap)
def col(*items,gap=10):return layout(True,*items,gap=gap)
def box(l,kind='',pad=None):
    w=QFrame()
    w.setObjectName(kind)
    w.setLayout(l)
    if pad is not None:l.setContentsMargins(pad,pad,pad,pad)
    return w
def clear(l):
    while l.count():
        it=l.takeAt(0)
        if it.widget():
            it.widget().hide()
            it.widget().deleteLater()
        if it.layout():clear(it.layout())
def shrink(w):
    w.setMinimumWidth(0)
    w.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
    return w

class Card(QPushButton):
    def __init__(self,a,price,selected,summary='',warning=False,tip=''):
        super().__init__()
        self.name=a['name']
        self.price=price if a['enabled'] else '已停用'
        self.current=selected
        self.setObjectName('card')
        self.setMinimumWidth(80)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.summary=summary if a['enabled'] else '已停用'
        self.warning=warning
        self.setAccessibleName(self.name+' '+self.summary+' 本月预估 '+self.price)
        self.setToolTip(self.name+'   ·   本月预估 '+self.price+'\n'+a['url']+('\n'+tip if tip else ''))
        self.pic=card_logo(a)
        self.fade=QVariantAnimation(self)
        self.fade.setDuration(165)
        self.hover=0.
        self.fade.valueChanged.connect(self.animate)
    def animate(self,v):
        self.hover=v
        self.update()
    def slide(self,v):
        self.fade.stop()
        self.fade.setStartValue(self.hover)
        self.fade.setEndValue(v)
        self.fade.start()
    def enterEvent(self,e):self.slide(1.)
    def leaveEvent(self,e):self.slide(0.)
    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r=self.rect().adjusted(1,1,-1,-1)
        p.setPen(QPen(QColor('#6899e5'),1.35) if self.current or self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor('#e8f2ff' if self.current else '#f4f7fa').darker(100+int(3*self.hover)))
        p.drawRoundedRect(r,17,17)
        h,w=self.height(),self.width()
        size=min(46,int(h*.25))
        p.setRenderHint(QPainter.SmoothPixmapTransform); p.drawPixmap(QRect((w-size)//2,int(.09*h-self.hover*2),size,size),self.pic)
        p.setPen(QColor(INK))
        p.setFont(font(20 if w>=162 else 17,600))
        p.drawText(QRect(7,int(.37*h),w-14,26),Qt.AlignCenter,p.fontMetrics().elidedText(self.name,Qt.ElideRight,w-18))
        p.setFont(font(16 if w>=162 else 14,600))
        p.setPen(QColor('#a04413' if self.warning else '#143F83' if self.current else '#32445D'))
        p.drawText(QRect(4,int(.56*h),w-8,24),Qt.AlignCenter,p.fontMetrics().elidedText(self.summary,Qt.ElideRight,w-10))
        p.setFont(font(13,400))
        p.setPen(QColor(MUTED))
        note='本月预估 '+self.price if self.price!='已停用' else ''
        p.drawText(QRect(4,int(.75*h),w-8,21),Qt.AlignCenter,p.fontMetrics().elidedText(note,Qt.ElideRight,w-10))
        p.end()

# Local, recolorable line art. No remote favicons and no uploaded SVG code.
MARKS={
'星轨':'<ellipse cx="12" cy="12" rx="11" ry="4.4" transform="rotate(-38 12 12)"/><circle cx="12" cy="12" r="7.4"/><circle cx="10" cy="10" r="1.6" fill="none" stroke="none"/>',
'立方':'<path d="M12 2L21 7V17L12 22L3 17V7ZM12 22V12L21 7M12 12L3 7M7.5 4.5L16.5 9.5"/>',
'纸飞机':'<path d="M2 10L22 3L15 22L10 14ZM10 14L22 3M10 14L8 20L12 17"/>',
'层叠':'<path d="M2 8L12 3L22 8L12 13ZM2 12L12 17L22 12M2 16L12 21L22 16"/>',
'山峰':'<path d="M2 20L10 4L14 12L17 7L23 20ZM6 12L10 10L12 12L14 12M14 12L10 20"/>',
'脉冲':'<path d="M2 13H6L9 4L13 20L16 10L18 13H22"/><path opacity=".4" d="M4 8A9 9 0 0 1 19 6M20 17A9 9 0 0 1 5 18"/>',
'星群':'<path d="M10 4Q11 12 18 13Q11 14 10 22Q9 14 2 13Q9 12 10 4ZM19 2V8M16 5H22M19 18V21M17.5 19.5H20.5"/>',
'云端':'<path d="M6.5 18.5H18A4.5 4.5 0 0 0 18.5 9.5A6.6 6.6 0 0 0 5.5 10A4.3 4.3 0 0 0 6.5 18.5Z"/>',
'连接':'<path d="M9 15L15 9M14 16L10 20A4.3 4.3 0 0 1 4 14L8 10M10 8L14 4A4.3 4.3 0 0 1 20 10L16 14"/>',
'芯片':'<rect x="5" y="5" width="14" height="14" rx="3"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M9 2V5M15 2V5M9 19V22M15 19V22M2 9H5M2 15H5M19 9H22M19 15H22"/>',
'花瓣':''.join(f'<ellipse cx="12" cy="7" rx="3.6" ry="5" transform="rotate({i*60} 12 12)"/>' for i in range(6)),
'实验':'<path d="M8 2H16M9 2V9L3 19Q2 22 6 22H18Q22 22 21 19L15 9V2M7 13H17"/><circle cx="10" cy="17" r="1"/>',
'网络':'<path d="M6 7L10 11M14 11L18 7M12 15V18M4.5 8V14L10 19M19.5 8V14L14 19"/><circle cx="4.5" cy="5.5" r="2.5"/><circle cx="19.5" cy="5.5" r="2.5"/><circle cx="12" cy="12" r="2.8"/><circle cx="12" cy="20" r="2.2"/>',
'罗盘':'<circle cx="12" cy="12" r="9.6"/><path d="M17.2 6.8L14 14L6.8 17.2L10 10ZM10 10L14 14"/>',
'新芽':'<path d="M12 21V15C12 9 15 5 22 5C22 12 18.5 15 12 15ZM12 17C5 17 2 13 2 8C8 8 12 11 12 17ZM12 15L17 10M12 17L7 13"/>',
'闪电':'<path d="M14 2L3 14H10L9 22L21 9H13Z" stroke-width="2"/>',
'潮汐':'<path d="M2 8Q6 3.5 12 8T22 8M2 12.5Q6 8 12 12.5T22 12.5M2 17Q6 12.5 12 17T22 17" stroke-width="2"/>',
'护盾':'<path d="M12 2Q16 4.8 20.5 5V11Q20.5 18 12 22Q3.5 18 3.5 11V5Q8 4.8 12 2ZM8 11.8L11 14.8L16 9.3"/>',
'月光':'<path d="M10 3A9.4 9.4 0 1 0 21 15A9 9 0 0 1 10 3ZM18 2Q18.3 6 22 6Q18.3 6.3 18 10Q17.7 6.3 14 6Q17.7 6 18 2Z"/>',
'热气球':'<path d="M9 17C6 14 4 12 4 9C4 5 7.5 2 12 2S20 5 20 9C20 12 18 14 15 17ZM12 2C8 5 8 12 12 17C16 12 16 5 12 2ZM9.5 20L10 22H14L14.5 20"/>'
}
COLORS={'湖蓝':'#2865C3','松绿':'#128078','紫藤':'#7654C9','琥珀':'#BF7415','靛青':'#414DA9','赤陶':'#BF5139','莓红':'#AF477A','石墨':'#3A5069'}
paths.update(MARKS)
paths['checkmark']='<path d="M4 12L10 18L20 6" stroke-width="2.6"/>'
def automatic_logo(url):
    from urllib.parse import urlsplit
    import hashlib
    try:host=urlsplit(url).hostname or ''
    except ValueError:host=''
    logo={'api.moonshot.cn':'kimi','api.moonshot.ai':'kimi','api.deepseek.com':'deep','api.openai.com':'open',
          'dashscope.aliyuncs.com':'cloud','generativelanguage.googleapis.com':'spark'}.get(host)
    if logo:return logo,None
    digest=hashlib.sha256(host.encode()).digest()
    return list(MARKS)[digest[0]%len(MARKS)],list(COLORS)[digest[1]%len(COLORS)]

def valid_choice(choice):
    return (isinstance(choice,list) and len(choice)==2 and all(isinstance(s,str) for s in choice)
            and choice[0] in MARKS and choice[1] in COLORS)

def card_logo(a,size=50,custom=None):
    chosen=custom if custom is not None else a.get('logo')
    mark,tint=chosen if valid_choice(chosen) else automatic_logo(a['url'])
    return symbol(mark,size,COLORS.get(tint,MUTED))

class LogoPicker(QDialog):
    def __init__(self,parent,account):
        super().__init__(parent)
        self.setWindowTitle('选择账户图标')
        self.a=account
        self.choice=list(account['logo']) if valid_choice(account.get('logo')) else []
        self.auto_mark,self.auto_color=automatic_logo(account['url'])
        self.color=self.choice[1] if self.choice else self.auto_color or '湖蓝'
        self.preview=QLabel()
        self.preview.setFixedSize(72,72)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet('background:#edf4fc;border-radius:16px')
        self.swatches={}
        self.tiles={}
        grid=QGridLayout()
        grid.setContentsMargins(0,0,0,0)
        grid.setSpacing(8)
        for i,k in enumerate(MARKS):
            b=button('',lambda k=k:self.select(k),tip=k)
            b.setFixedSize(80,54)
            b.setIconSize(QSize(34,34))
            self.tiles[k]=b
            grid.addWidget(b,i//5,i%5)
        palette=row(gap=12)
        for k,v in COLORS.items():
            b=button('',lambda k=k:self.tint(k),tip=k)
            b.setFixedSize(43,38)
            self.swatches[k]=b
            palette.addWidget(b)
        self.caption=label('',15,MUTED)
        header=col(label('账户图标',22,INK,600),self.caption,gap=5)
        auto=button('自动识别',lambda:self.select(''),'link')
        body=col(row(header,None,self.preview),label('图案',15,INK,600),grid,label('颜色',15,INK,600),palette,5,
                 row(auto,None,button('取消',self.reject),button('使用图标',self.accept,'primary')),gap=10)
        body.setContentsMargins(24,18,24,20)
        self.setLayout(body)
        self.draw()
        (self.tiles[self.choice[0]] if self.choice else auto).setFocus()
    def select(self,k):
        if not k:self.color=self.auto_color or '湖蓝'
        self.choice=[k,self.color] if k else []
        self.draw()
    def tint(self,c):
        self.color=c
        self.select(self.choice[0] if self.choice else self.auto_mark if self.auto_color else '星轨')
    def draw(self):
        self.caption.setText('  ·  '.join(self.choice) if self.choice else '自动识别  ·  可自选图案和颜色')
        self.preview.setPixmap(card_logo(self.a,42,self.choice))
        for k,b in self.tiles.items():
            b.setIcon(QIcon(symbol(k,34,COLORS[self.color])))
            selected=self.choice and self.choice[0]==k
            self.tile(b,selected)
        for k,b in self.swatches.items():
            b.setStyleSheet('QPushButton{min-height:36px;padding:0;background:'+COLORS[k]+';color:white;border-radius:10px;} QPushButton:focus{border:2px solid #172c48;}')
            b.setIcon(QIcon(symbol('checkmark',22,'#ffffff')) if self.color==k else QIcon())
            b.setIconSize(QSize(22,22))
    def tile(self,b,on):
        edge='#518BE2' if on else '#F1F5F9'
        bg='#E8F1FF' if on else '#F1F5F9'
        b.setStyleSheet('QPushButton{min-height:50px;padding:0;background:'+bg+';border-radius:12px;border:1px solid '+edge+';}QPushButton:hover{background:#E4ECF7;}QPushButton:focus{border:2px solid #518BE2;}')
