import os, sqlite3, time, threading, json, base64
from datetime import datetime, timezone
from flask import Flask, request, jsonify, send_from_directory
from pywebpush import webpush, WebPushException
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pathlib import Path
app=Flask(__name__,static_folder=None)
DB=os.environ.get('DB_PATH','subscriptions.db')
KEY=os.environ.get('VAPID_PRIVATE_KEY','vapid.pem')
CONTACT=os.environ.get('VAPID_SUBJECT','mailto:admin@example.com')
TARGET=datetime.fromisoformat('2027-01-01T00:00:00+05:00').timestamp()
DUE=TARGET-3600
def db():
 c=sqlite3.connect(DB,timeout=20);c.execute('CREATE TABLE IF NOT EXISTS subs(endpoint TEXT PRIMARY KEY, data TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0)');c.execute('CREATE TABLE IF NOT EXISTS tests(endpoint TEXT PRIMARY KEY, due REAL NOT NULL)');return c
@app.get('/')
def index():return send_from_directory('.', 'index.html')
@app.get('/<name>')
def static(name):
 if name not in ('sw.js','manifest.webmanifest','icon.png'):return '',404
 return send_from_directory('.',name)
@app.get('/api/key')
def key():
 k=serialization.load_pem_private_key(Path(KEY).read_bytes(),password=None)
 raw=k.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
 return jsonify(key=base64.urlsafe_b64encode(raw).decode().rstrip('='))
@app.post('/api/subscribe')
def subscribe():
 d=request.get_json(silent=True) or {}; ep=d.get('endpoint',''); keys=d.get('keys',{})
 if not isinstance(ep,str) or not ep.startswith('https://') or not isinstance(keys,dict) or not keys.get('p256dh') or not keys.get('auth'):return jsonify(error='invalid subscription'),400
 # Restrict to browser push services, not arbitrary URLs.
 from urllib.parse import urlparse
 host=urlparse(ep).hostname or ''
 if not (host=='fcm.googleapis.com' or host.endswith('.push.services.mozilla.com') or host.endswith('.notify.windows.com') or host=='web.push.apple.com'):return jsonify(error='unsupported push service'),400
 with db() as c:c.execute('INSERT OR IGNORE INTO subs(endpoint,data) VALUES (?,?)',(ep,json.dumps(d)))
 return jsonify(ok=True)
@app.post('/api/test')
def test_push():
 d=request.get_json(silent=True) or {}; ep=d.get('endpoint','')
 if not isinstance(ep,str):return jsonify(error='invalid endpoint'),400
 with db() as c:
  if not c.execute('SELECT 1 FROM subs WHERE endpoint=?',(ep,)).fetchone():return jsonify(error='subscribe first'),404
  c.execute('INSERT INTO tests(endpoint,due) VALUES (?,?) ON CONFLICT(endpoint) DO UPDATE SET due=excluded.due',(ep,time.time()+30))
 return jsonify(ok=True)
def send_tests():
 with db() as c: rows=c.execute('SELECT tests.endpoint,subs.data FROM tests JOIN subs ON tests.endpoint=subs.endpoint WHERE tests.due<=?',(time.time(),)).fetchall()
 for ep,data in rows:
  try:
   webpush(subscription_info=json.loads(data),data=json.dumps({'title':'🔔 Тестовое уведомление','body':'Проверка push: прошло 30 секунд! 🎄','tag':'newyear-test'}),vapid_private_key=KEY,vapid_claims={'sub':CONTACT},ttl=120)
   with db() as c:c.execute('DELETE FROM tests WHERE endpoint=?',(ep,))
  except WebPushException as e:
   if e.response is not None and e.response.status_code in (404,410):
    with db() as c:c.execute('DELETE FROM tests WHERE endpoint=?',(ep,));c.execute('DELETE FROM subs WHERE endpoint=?',(ep,))
   else: print('Test push error',str(e),flush=True)
def worker():
 while True:
  try:
   now=time.time()
   send_tests()
   if DUE<=now<TARGET:
    with db() as c: rows=c.execute('SELECT endpoint,data FROM subs WHERE sent=0').fetchall()
    for ep,data in rows:
     try:
      webpush(subscription_info=json.loads(data),data=json.dumps({'title':'🎄 До Нового года 1 час!','body':'Остался всего один час до наступления 2027 года! 🎆'}),vapid_private_key=KEY,vapid_claims={'sub':CONTACT},ttl=3600)
      with db() as c:c.execute('UPDATE subs SET sent=1 WHERE endpoint=?',(ep,))
     except WebPushException as e:
      if e.response is not None and e.response.status_code in (404,410):
       with db() as c:c.execute('DELETE FROM subs WHERE endpoint=?',(ep,))
      else: print('Push error',str(e),flush=True)
  except Exception as e:print('Worker error',str(e),flush=True)
  time.sleep(1)
if __name__=='__main__':
 threading.Thread(target=worker,daemon=True).start();app.run(host='0.0.0.0',port=int(os.environ.get('PORT','8000')),use_reloader=False)
