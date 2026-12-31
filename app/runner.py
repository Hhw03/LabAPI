import sys, re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import core
j=sys.argv[1]
if not re.fullmatch('[0-9a-f]{32}',j): raise SystemExit(2)
file=core.HOME/(j+'.batch')
data=file.read_bytes()
file.unlink()
core.local_run(core.unpack(data))
