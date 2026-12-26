"""Single-worker device registry on the existing persistent volume."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import time

from constants import data_path
from utils.atomic import atomic_open
from utils.coach_api import require


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Devices:
    def __init__(self):
        self.codes = {}
        self.path = Path(data_path('overlay_devices.json'))

    def issue(self, owner):
        now = time.monotonic()
        self.codes = {k:v for k,v in self.codes.items() if v[0]!=owner and v[1]>now}
        require(len(self.codes)<100)
        code = secrets.token_urlsafe(32)
        self.codes[digest(code)] = owner,now+120
        return code

    def registry(self):
        try:
            return json.loads(self.path.read_text('utf8'))
        except FileNotFoundError:
            return {}

    def save(self, rows):
        with atomic_open(self.path) as f:
            json.dump({k:v for k,v in rows.items() if v['expires']>time.time()-30*86400},f)

    def devices(self, owner):
        return [v for v in self.registry().values() if v['owner']==owner
                and not v.get('revoked') and v['expires']>time.time()]

    def revoke(self, owner, device=None):
        if not device:
            self.codes = {k:v for k,v in self.codes.items() if v[0]!=owner}
        rows = self.registry()
        changed = False
        for v in rows.values():
            if v['owner']==owner and (not device or v['device']==device):
                v['revoked'] = changed = True
        if changed:
            self.save(rows)
        return changed

    def authorize(self, key, pair=False):
        rows = self.registry()
        now = int(time.time())
        ttl = max(1,min(365,int(os.getenv('OVERLAY_DEVICE_DAYS','30'))))*86400
        token = None
        if pair:
            owner,until = self.codes.pop(key,(None,0))
            if not owner or until<=time.monotonic():
                return None,'invalid or expired code'
            if len(self.devices(owner))>=8 or len(rows)>=5000:
                return None,'device limit'
            token = secrets.token_urlsafe(32)
            key = digest(token)
            rows[key] = dict(owner=owner,device=secrets.token_hex(6),expires=now+ttl)
            self.save(rows)
        v = rows.get(key)
        if not v:
            return None,'invalid'
        if v.get('revoked'):
            return None,'revoked'
        if now>=v['expires']:
            return None,'expired'
        if v['expires']<=now+ttl-min(86400,ttl//2):
            v['expires'] = now+ttl
            self.save(rows)
        return v,token
