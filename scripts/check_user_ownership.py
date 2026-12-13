"""Focused real HTTP check: a User cannot read or change another user's order."""
import json,os,subprocess,time,urllib.request,urllib.error,http.cookiejar
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
logs=Path('logs');logs.mkdir(exist_ok=True)
def client():return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def req(c,path,data=None,method=None):
    request=urllib.request.Request('http://127.0.0.1:5057/api/'+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json'},method=method)
    try:
        with c.open(request,timeout=10) as r:return r.status,json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:return e.code,json.loads(e.read() or b'{}')
def login(c,name,password):
    _,p=req(c,'puzzle');ids=[x['id'] for x in sorted(p['pieces'],key=lambda x:x['source'])]
    assert req(c,'login',dict(login=name,password=password,pieces=ids))[0]==200
results=[]
def check(name,expected,actual):
    ok=actual==expected;results.append(dict(name=name,expected=expected,actual=actual,passed=ok));print(('PASS ' if ok else 'FAIL ')+name)
output=open(logs/'ownership-server.txt','w',encoding='utf-8')
p=subprocess.Popen(['dotnet','bin/Debug/net10.0/ProductionLab.dll'],env=dict(os.environ,PP05_URL='http://127.0.0.1:5057'),stdout=output,stderr=subprocess.STDOUT)
admin=client();user=client();oid=None
try:
    for _ in range(100):
        try:req(admin,'info');break
        except OSError:time.sleep(.1)
    login(admin,'admin','Admin-05!');login(user,'student','Student-05!')
    status,me=req(user,'me');check('Authenticated test account has role User','User',me['role'])
    _,cat=req(admin,'catalog')
    _,o=req(admin,'orders',dict(customer=cat['customers'][0]['id'],product=1,quantity=1));oid=o['id']
    check('Owner can read own order',200,req(admin,f'orders/{oid}/cost')[0])
    check('User cannot read foreign order',403,req(user,f'orders/{oid}/cost')[0])
    _,orders=req(user,'orders');check('Foreign order absent from User list',False,any(x['id']==oid for x in orders))
    check('User cannot change foreign order',403,req(user,f'orders/{oid}',dict(status='В производстве'),'PUT')[0])
    req(user,f'orders/{oid}',method='DELETE')
    check('User delete does not remove foreign order',200,req(admin,f'orders/{oid}/cost')[0])
    check('User cannot list accounts',403,req(user,'users')[0])
finally:
    if oid is not None:req(admin,f'orders/{oid}',method='DELETE')
    p.terminate();p.wait(timeout=15);output.close()
    (logs/'user-ownership.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),'utf-8')
passed=sum(x['passed'] for x in results)
print(f'TOTAL PASS={passed}; FAIL={len(results)-passed}')
raise SystemExit(0 if passed==7 else 1)
