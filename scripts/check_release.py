"""Conservative release check, not a replacement for an independent secret scanner."""
from pathlib import Path
import json,re,sys
ROOT=Path(__file__).resolve().parents[1]
SKIP={'.git','.venv','venv','__pycache__','.pytest_cache','.gradle','build'}
BLOCKED={'.db','.sqlite','.sqlite3','.log','.csv','.pem','.key','.jks','.keystore','.apk','.aab','.zip'}
FORBIDDEN={'google-services.json','local.properties','runtime.env','config.json','.env'}
PATTERNS=[r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',r'AIza[0-9A-Za-z_-]{35}',r'\bgh[pousr]_[A-Za-z0-9]{30,}\b',r'\bAKIA[A-Z0-9]{16}\b',r'\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b']
issues=[];count=0
for p in ROOT.rglob('*'):
    rel=p.relative_to(ROOT)
    if any(x in SKIP for x in rel.parts) or p.is_dir():continue
    count+=1
    if 'state' in rel.parts or p.name in FORBIDDEN or p.name.startswith('service-account') or p.suffix.lower() in BLOCKED:issues.append(f'private artifact: {rel}');continue
    try:s=p.read_text(encoding='utf-8')
    except UnicodeError:issues.append(f'unexpected binary: {rel}');continue
    if p.name!='check_release.py' and any(re.search(pat,s) for pat in PATTERNS):issues.append(f'possible secret: {rel}')
    if p.name!='check_release.py' and re.search(r'\b[A-Z0-9]{9,}@[A-Z0-9.-]+\.[A-Z]{2,}\b',s,re.I):issues.append(f'possible private contact: {rel}')
example=json.loads((ROOT/'config/config.example.json').read_text())
if example['api_base_url'] or example['enable_mutations'] or example['quote_fixture'] or example['order_fixture'] or any(example['tracking_anchors'].values()):issues.append('live template is not inert')
for line in (ROOT/'config/runtime.env.example').read_text().splitlines():
    if line and not line.startswith('#') and ('=' not in line or line.split('=',1)[1]):issues.append('runtime template has populated value')
if issues:
    print('\n'.join(issues));sys.exit(1)
print(f'PASS: {count} source and documentation files; live templates blank and disabled; no prohibited artifact or common secret patterns.')

