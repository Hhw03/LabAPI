"""Launch the packaged exe with a dedicated, empty user profile. No keys, no paid requests."""
import subprocess,sys,tempfile,os,time
from pathlib import Path
from PySide6.QtCore import QLockFile
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    d=Path(tmp)/'LabAPI3'
    d.mkdir()
    env=dict(os.environ,LOCALAPPDATA=tmp,CODEX_HOME=tmp)
    lock=QLockFile(str(d/'desktop.lock'))
    assert lock.tryLock(0)
    p=subprocess.run([str(root/'LabAPI.exe')],cwd=root,env=env,timeout=10)
    for i in range(80):
        if (d/'show').exists():break
        time.sleep(.15)
    assert (d/'show').exists() and (d/'lab.sqlite').exists(),(d/'startup.log').read_text() if (d/'startup.log').exists() else p
    lock.unlock()
    print('PASS exe -> pythonw -> start.py -> desktop single-instance handoff')
sys.path.insert(0,str(root/'app'))
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    os.environ.update(LOCALAPPDATA=tmp,CODEX_HOME=tmp,QT_QPA_PLATFORM='offscreen')
    import desktop
    def marker(stage):
        if stage=='ready':
            w=next(w for w in desktop.QApplication.topLevelWidgets() if isinstance(w,desktop.Window))
            assert w.isVisible()
            desktop.QTimer.singleShot(130,desktop.QApplication.quit)
    assert desktop.main(marker)==0
    print('PASS desktop start and shutdown')
