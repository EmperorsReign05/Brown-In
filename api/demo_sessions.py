"""Bounded single-process temporary simulation sessions, not user authentication."""
import os
import secrets
import tempfile
import threading
import time
import ledger

_lock=threading.RLock()
_sessions={}
MAX_SESSIONS=64
TTL_SECONDS=3600


def _cleanup(now):
    for key,item in list(_sessions.items()):
        if item['users']==0 and now-item['touched']>TTL_SECONDS:
            item['directory'].cleanup()
            del _sessions[key]


def create():
    with _lock:
        _cleanup(time.monotonic())
        if len(_sessions)>=MAX_SESSIONS: return None
        directory=tempfile.TemporaryDirectory(prefix='brownin-demo-')
        db=os.path.join(directory.name,'sample.db')
        try: ledger.init_db(db)
        except BaseException:
            directory.cleanup(); raise
        token=secrets.token_urlsafe(32)
        _sessions[token]={'directory':directory,'db':db,'touched':time.monotonic(),'users':0}
        return token


def acquire(token):
    with _lock:
        now=time.monotonic(); _cleanup(now)
        item=_sessions.get(token)
        if item is None: return None
        item['users']+=1; item['touched']=now
        return item['db']


def release(token):
    with _lock:
        item=_sessions.get(token)
        if item: item['users']-=1; item['touched']=time.monotonic()
