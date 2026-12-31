"""Render the README demo from synthetic records in a disposable profile."""
import os
import sys
import tempfile
import time
from pathlib import Path

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
root = Path(__file__).resolve().parents[1]
os.environ.update(LOCALAPPDATA=tmp.name, CODEX_HOME=tmp.name, QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, str(root / "app"))
import desktop as ui
import core

app = ui.QApplication([])
ui.theme(app)
core.init()
core.put("last", time.time())
providers = [
    ("Kimi", ["kimi-k3.2-flash", "kimi-k3.1-pro", "kimi-k3", "kimi-k2.6", "kimi-k2.7-code"]),
    ("DeepSeek", ["deepseek-flash", "deepseek-v4-pro"]),
    ("OpenAI", ["gpt-4.1", "gpt-4.1-mini", "gpt-4.1-nano"]),
    ("百炼", ["qwen-plus", "qwen-flash", "qwen-max"]),
    ("Gemini", ["gemini-2.5-flash", "gemini-2.5-pro"]),
]
t = time.localtime()
now = time.mktime((t.tm_year,t.tm_mon,1,15,32,0,0,0,-1))
ids = []
for i, (name, models) in enumerate(providers):
    a = core.save(core.new(name, core.PRESETS[name], "unused-demo-value", models))
    ids.append(a)
    project = ["最短路径", "链路预测", "社团识别", "最短路径", "链路预测"][i]
    spec = core.plan(a, project, "第一组", "10", {models[0]: ["2", "8"]})
    job = core.uid()
    with core.db(True) as db:
        for seq in range([48, 36, 16, 12, 24][i]):
            n = 368 + (seq * 73 + i * 31) % 700
            m = 82 + (seq * 11 + i * 17) % 180
            core.record(db, job, spec, dict(seq=seq, at=now-60*seq-5*i, model=models[0],
                        actual=models[0], state="ok", inp=n, out=m, cost=2*n+8*m,
                        hold=0, ms=850+seq, tag="sample-"+str(seq+1)))

w = ui.Window()
w.timer.stop()
w.resize(1180, 710)
w.show()
w.nav[0].setFocus()
output = root / "build/frames"
output.mkdir(parents=True, exist_ok=True)
frames = []
def snap(delay, still=None):
    for _ in range(4):
        app.processEvents()
        app.sendPostedEvents(None, ui.QEvent.DeferredDelete)
    screen = w.grab()
    name = str(len(frames))+".png"
    assert screen.save(str(output / name))
    if still:
        assert screen.save(str(root / "docs" / still))
    frames.append((name, delay))

snap(2000)
w.choose(ids[1])
snap(1350)
for term in ("k","ki","kimi"):
    w.q.setText(term)
    snap(180 if term!="kimi" else 1300)
w.q.clear()
snap(950)
w.go(1)
snap(2200,"history.png")
for term in ("最短","最短路径"):
    w.f.setText(term)
    snap(400 if term=="最短" else 1700)
w.f.clear()
w.go(2)
snap(2100,"settings.png")
w.go(0)
snap(650)
w.close()
import json
(output/"frames.json").write_text(json.dumps(frames))
