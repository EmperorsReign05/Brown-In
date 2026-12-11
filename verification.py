"""Content fingerprint shared by the verification runner and live scorecard."""
import hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def source_fingerprint():
    paths=set(ROOT.glob('*.py'))
    for directory in ('api','ledger','twin','policy','envelope','emulator','forecasts','scenarios','tests','web/src','scripts'):
        paths.update(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix in ('.py','.tsx','.ts','.css','.sh'))
    paths.update(ROOT/name for name in ('requirements.txt','web/package.json','web/package-lock.json','web/tsconfig.json','Makefile','docs/limits.md'))
    digest=hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path.relative_to(ROOT)).encode()); digest.update(path.read_bytes())
    return digest.hexdigest()
