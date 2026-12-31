"""Compile the same Qt resource as the header into a multi-resolution Windows icon."""
import os,struct,sys
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'app'))
from style import QApplication,QBuffer,QIODevice,QIcon,symbol
app=QApplication([])
sizes=(16,20,24,32,40,48,64,96,128,256)
directory=bytearray(struct.pack('<HHH',0,1,len(sizes)))
data=bytearray()
for s in sizes:
    buf=QBuffer()
    buf.open(QIODevice.WriteOnly)
    assert symbol('labkey',s//2).save(buf,'PNG')
    png=bytes(buf.data())
    directory.extend(struct.pack('<BBBBHHII',s%256,s%256,0,0,1,32,len(png),6+16*len(sizes)+len(data)))
    data.extend(png)
icon=root/'LabAPI.ico'
icon.write_bytes(directory+data)
print('Windows ICO',len(data), 'bytes', sizes)
