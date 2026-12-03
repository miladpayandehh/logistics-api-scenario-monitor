"""Configuration, deliberately independent of any carrier."""
import json, os
from pathlib import Path
from urllib.parse import urlsplit
ROOT = Path(__file__).resolve().parents[1]
VERSIONS = ('v3', 'v4')
SERVICES = ('pricing', 'create', 'tracking', 'cancel')

def load(path=None):
    p = Path(path or (os.environ.get('MONITOR_CONFIG') or ROOT/'config/config.json'))
    c = json.loads(p.read_text())
    if c['mode'] not in ('demo', 'live'): raise ValueError('invalid mode')
    u = urlsplit(c['api_base_url'])
    if u.username or u.password or u.query or u.fragment: raise ValueError('invalid base URL')
    if c['mode'] == 'demo':
        if u.scheme != 'http' or u.hostname not in ('127.0.0.1','localhost'): raise ValueError('demo requires loopback')
    elif u.scheme != 'https' or not u.hostname: raise ValueError('live adapter requires HTTPS')
    if not 1 <= c['timeout_seconds'] <= 30: raise ValueError('invalid timeout')
    if not set(c['slow_alert_services']) <= set(SERVICES): raise ValueError('invalid slow policy')
    return c

def state_dir():
    p = Path((os.environ.get('MONITOR_STATE') or ROOT/'state'))
    p.mkdir(mode=0o700,parents=True,exist_ok=True)
    return p
