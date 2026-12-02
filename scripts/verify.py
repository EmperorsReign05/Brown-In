"""Run requested checks; publish measured evidence only for the tested source tree."""
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from verification import source_fingerprint

def main():
    fingerprint=source_fingerprint()
    checks=[('Full pytest suite',[sys.executable,'-m','pytest','tests/','-q']),('Controller selfcheck',[sys.executable,'brownin_v2.py','selfcheck']),('Reproducible results',['make','results']),('Frontend production build',['npm','run','build','--prefix','web'])]
    report={'passed':False,'source_fingerprint':fingerprint,'timestamp':datetime.now(timezone.utc).isoformat(),'checks':[]}
    (ROOT/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
    for heading,command in checks:
        print(f'\n## {heading}',flush=True)
        result=subprocess.run(command,cwd=ROOT,env={**os.environ,'PYTHON':sys.executable},text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        print(result.stdout,flush=True)
        report['checks'].append({'name':heading,'command':command,'exit_code':result.returncode,'output':result.stdout})
    report['passed']=all(r['exit_code']==0 for r in report['checks']) and source_fingerprint()==fingerprint
    (ROOT/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
    return 0 if report['passed'] else 1
if __name__=='__main__': sys.exit(main())
