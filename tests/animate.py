"""Run after preview.py with Pillow installed."""
import json
from pathlib import Path
from PIL import Image
root = Path(__file__).resolve().parents[1]
folder = root / "build/frames"
frames = json.loads((folder/"frames.json").read_text())
images = [Image.open(folder/name).convert("RGB") for name, _ in frames]
images[0].save(root/"docs/overview.gif", save_all=True, append_images=images[1:],
               duration=[delay for _, delay in frames], loop=0, optimize=True)
