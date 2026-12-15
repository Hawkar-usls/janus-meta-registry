import hashlib, json, os, sqlite3, subprocess, sys, tempfile

def connect(path):
    c=sqlite3.connect(path, isolation_level=None)
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('PRAGMA synchronous=FULL')
    c.execute('PRAGMA foreign_keys=ON')
    return c

def init(c):
    c.executescript('''CREATE TABLE IF NOT EXISTS active(ns TEXT PRIMARY KEY, digest TEXT NOT NULL, epoch INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS tombstone(ns TEXT, digest TEXT, PRIMARY KEY(ns,digest));
    CREATE TABLE IF NOT EXISTS counter(ns TEXT PRIMARY KEY, epoch INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS cache(ns TEXT, epoch INTEGER, key TEXT, value INTEGER, PRIMARY KEY(ns,epoch,key));''')

def register(c,ns,digest):
    c.execute('BEGIN IMMEDIATE')
    try:
        if c.execute('SELECT 1 FROM tombstone WHERE ns=? AND digest=?',(ns,digest)).fetchone():
            c.rollback(); return None
        old=c.execute('SELECT digest,epoch FROM active WHERE ns=?',(ns,)).fetchone()
        if old and old[0]==digest:
            c.commit(); return old[1]
        if old:
            c.execute('INSERT OR IGNORE INTO tombstone VALUES(?,?)',(ns,old[0]))
        c.execute('DELETE FROM cache WHERE ns=?',(ns,))
        c.execute('INSERT INTO counter VALUES(?,1) ON CONFLICT(ns) DO UPDATE SET epoch=epoch+1',(ns,))
        epoch=c.execute('SELECT epoch FROM counter WHERE ns=?',(ns,)).fetchone()[0]
        c.execute('INSERT OR REPLACE INTO active VALUES(?,?,?)',(ns,digest,epoch));c.commit();return epoch
    except BaseException:
        c.rollback();raise

def put(c,ns,digest,epoch,key,value):
    c.execute('BEGIN IMMEDIATE')
    try:
        if c.execute('SELECT digest,epoch FROM active WHERE ns=?',(ns,)).fetchone()!=(digest,epoch):
            c.rollback();return False
        c.execute('INSERT OR REPLACE INTO cache VALUES(?,?,?,?)',(ns,epoch,key,value));c.commit();return True
    except BaseException:
        c.rollback();raise

def revoke(c,ns,digest,epoch,crash=False):
    c.execute('BEGIN IMMEDIATE')
    try:
        if c.execute('SELECT digest,epoch FROM active WHERE ns=?',(ns,)).fetchone()!=(digest,epoch):
            c.rollback();return False
        c.execute('INSERT INTO tombstone VALUES(?,?)',(ns,digest))
        c.execute('DELETE FROM cache WHERE ns=?',(ns,));c.execute('DELETE FROM active WHERE ns=?',(ns,))
        if crash:os._exit(23)
        c.commit();return True
    except BaseException:
        c.rollback();raise

def get(c,ns,key):
    row=c.execute('SELECT c.value FROM cache c JOIN active a ON a.ns=c.ns AND a.epoch=c.epoch WHERE c.ns=? AND c.key=?',(ns,key)).fetchone()
    return None if row is None else row[0]

def sha(s):return hashlib.sha256(s.encode()).hexdigest()

def run():
    results={k:0 for k in ['reopen_tombstone','stale_writer','unrelated_preservation','replacement_revocation','epoch_monotonic','crash_rollback','integrity']}
    for i in range(24):
        with tempfile.TemporaryDirectory() as d:
            p=d+'/state.db';c=connect(p);init(c)
            a,b,o=map(sha,[f'a{i}',f'b{i}',f'o{i}']);e=register(c,'x',a);oe=register(c,'other',o)
            assert put(c,'x',a,e,'k',i) and put(c,'other',o,oe,'k',99);c.close()
            assert subprocess.run([sys.executable,__file__,'crash',p,a,str(e)]).returncode==23
            c=connect(p);assert get(c,'x','k')==i and register(c,'x',a)==e;results['crash_rollback']+=1
            assert revoke(c,'x',a,e);c.close();c=connect(p)
            assert register(c,'x',a) is None and get(c,'x','k') is None;results['reopen_tombstone']+=1
            ne=register(c,'x',b);assert ne>e;results['epoch_monotonic']+=1
            assert not put(c,'x',a,e,'k',-1) and not revoke(c,'x',a,e) and put(c,'x',b,ne,'k',i+1);results['stale_writer']+=1
            third=sha(f'c{i}');te=register(c,'x',third);assert te>ne and register(c,'x',b) is None and get(c,'x','k') is None;results['replacement_revocation']+=1
            assert get(c,'other','k')==99;results['unrelated_preservation']+=1
            assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok';results['integrity']+=1;c.close()
    return {'cases':24,'results':results,'scope':'local SQLite file, WAL FULL, process exit before commit; no concurrent-writer stress, power loss, signed provenance, backup rollback or tamper resistance; tombstones scoped to namespace and digest, no re-admission path'}
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='crash':revoke(connect(sys.argv[2]),'x',sys.argv[3],int(sys.argv[4]),True)
    else:print(json.dumps(run(),indent=2))
