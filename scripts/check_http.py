"""Integration checks against the real MySQL database and a restartable .NET process.
Run from work: python scripts/check_http.py
Only qa20_* temporary records are removed; operator20 is retained for demonstration.
"""
import json, os, subprocess, time, urllib.request, urllib.error, http.cookiejar, shutil
from pathlib import Path
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
LOG = ROOT / 'logs'
LOG.mkdir(exist_ok=True)
MYSQL = os.environ.get('MYSQL_EXE') or shutil.which('mysql')
if not MYSQL: raise SystemExit('Set MYSQL_EXE to the full path of mysql.exe.')
DB = json.loads(Path('dataset.json').read_text('utf-8'))['database']
results = []
def sql(query, user='pp05_app', password='Practice05-app', fail=False):
    env = dict(os.environ, MYSQL_PWD=password)
    p = subprocess.run([MYSQL, '--host=127.0.0.1','--port=33405','--protocol=TCP',f'--user={user}',
        '--default-character-set=utf8mb4','--batch','--raw',DB,'--execute='+query], capture_output=True, encoding='utf-8',env=env)
    if p.returncode and not fail: raise RuntimeError(p.stderr)
    return p.returncode, p.stdout.strip(), p.stderr.strip()
def scalar(query): return sql(query)[1].splitlines()[-1]
def check(name, before, input, expected, actual, ok):
    results.append(dict(name=name,before=before,input=input,expected=expected,actual=actual,passed=bool(ok)))
    print(('PASS ' if ok else 'FAIL ')+name, flush=True)
def client(): return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def request(c,path,data=None,method=None):
    req=urllib.request.Request('http://127.0.0.1:5056/api/'+path,data=None if data is None else json.dumps(data).encode(),
        headers={'Content-Type':'application/json'},method=method)
    try:
        with c.open(req,timeout=10) as r: return r.status,json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e: return e.code,json.loads(e.read() or b'{}')
def login(c,name,password,puzzle=True):
    _,p=request(c,'puzzle'); pieces=sorted(p['pieces'],key=lambda x:x['source'])
    ids=[x['id'] for x in pieces]
    if not puzzle: ids[0],ids[1]=ids[1],ids[0]
    return request(c,'login',dict(login=name,password=password,pieces=ids))
def state(): return scalar("SELECT CONCAT(failed_attempts,'/',blocked) state FROM users WHERE login='operator20'")
output=open(LOG/'http-server.txt','w',encoding='utf-8')
def start():
    p=subprocess.Popen(['dotnet','bin/Debug/net10.0/ProductionLab.dll'],env=dict(os.environ,PP05_URL='http://127.0.0.1:5056'),stdout=output,stderr=subprocess.STDOUT)
    for _ in range(100):
        try:
            request(client(),'info'); return p
        except OSError: time.sleep(.1)
    raise RuntimeError('Server did not start')
p=start()
try:
    admin=client(); assert login(admin,'admin','Admin-05!')[0]==200
    user=dict(login='operator20',password='Operator-05!',fullName='Оператор производства V20',role='User',blocked=False)
    existing=sql("SELECT id FROM users WHERE login='operator20'")[1].splitlines()
    if len(existing)>1:
        uid=int(existing[-1]); request(admin,f'users/{uid}',user,'PUT')
    else:
        code,r=request(admin,'users',user); uid=r['id']
    check('Добавление пользователя', 'Учебная запись operator20', 'POST /api/users', '1 запись; 0/0',state(),state()=='0/0')
    code,r=request(admin,'users',dict(user,login='OPERATOR20'))
    check('Повтор логина','operator20 существует','OPERATOR20','HTTP 409',code,code==409)
    code,r=request(admin,f'users/{uid}',dict(user,fullName='Оператор смены V20',password=''),'PUT')
    check('Редактирование без смены пароля','Оператор производства V20','Новое имя; пустой пароль','HTTP 200; новое имя',scalar(f'SELECT full_name FROM users WHERE id={uid}'),code==200)
    op=client()
    for name,uname,password in [('Пустой ввод','operator20',''),('Неизвестный логин','qa20_unknown','Wrong-05!')]:
        code,r=login(op,uname,password)
        check(name,'0/0',uname+'; пароль не записывается','401; 0/0',[code,state()],code==401 and state()=='0/0')
    for i in [1,2]:
        code,r=login(op,'operator20','wrong')
        check(f'Ошибка пароля {i}',f'{i-1}/0','Неверный пароль; верный пазл',f'401; {i}/0',[code,state()],code==401 and state()==f'{i}/0')
    code,r=login(op,'operator20','Operator-05!')
    check('Успех после двух ошибок','2/0','Верный пароль и пазл','200; 0/0',[code,state()],code==200 and state()=='0/0')
    active=op; op=client()
    for i in [1,2,3]:
        code,r=login(op,'operator20','Operator-05!',False)
        st=f'{i}/{1 if i==3 else 0}'
        check(f'Ошибка пазла {i}',f'{i-1}/0','Верный пароль; неверный пазл',f'401; {st}',[code,state(),r],code==401 and state()==st)
    code,r=request(active,'orders')
    check('Отзыв действующего сеанса','Сеанс открыт до блокировки','GET /api/orders','HTTP 403',code,code==403)
    pid=p.pid; p.terminate(); p.wait(timeout=15); p=start()
    code,r=login(client(),'operator20','Operator-05!')
    check('Перезапуск при блокировке',f'Процесс {pid}; 3/1',f'Новый процесс {p.pid}; правильный вход','401; 3/1',[code,state(),r],code==401 and state()=='3/1' and pid!=p.pid)
    admin=client(); assert login(admin,'admin','Admin-05!')[0]==200
    code,r=request(admin,f'users/{uid}/unblock',{})
    op=client(); success=login(op,'operator20','Operator-05!')[0]
    check('Снятие блокировки','3/1','POST unblock; правильный вход','0/0; HTTP 200',[state(),success],state()=='0/0' and success==200)
    code,r=request(op,'users'); code2,_=request(op,'users',dict(user,login='qa20_forbidden'))
    check('HTTP: роль User','Оператор авторизован','GET и POST /api/users','403, 403',[code,code2],code==code2==403)
    customer=scalar('SELECT id FROM customers ORDER BY id LIMIT 1')
    created=[]
    for qty,expected in [(1,'8809.68'),(2,'17619.36'),(5,'44048.40')]:
        code,r=request(op,'orders',dict(customer=customer,product=1,quantity=qty)); oid=r['id'];created.append(oid)
        _,cost=request(op,f'orders/{oid}/cost'); dbcost=scalar(f'SELECT total FROM v_order_cost WHERE id={oid}')
        check(f'Стоимость Q={qty}','Нормы V20-01',f'product=1; quantity={qty}',expected,dict(order=oid,http=cost,sql=dbcost),Decimal(str(cost['total']))==Decimal(expected)==Decimal(dbcost))
    oid=created[0]
    code,_=request(admin,f'orders/{oid}/cost')
    check('HTTP: чужой заказ','Заказ оператора','Запрос из другого сеанса admin','403',code,code==403)
    before=scalar('SELECT COUNT(*) FROM orders')
    code,_=request(op,'orders',dict(customer=customer,product=1,quantity=0))
    check('Количество 0',before,'quantity=0','400; число заказов прежнее',[code,scalar('SELECT COUNT(*) FROM orders')],code==400 and scalar('SELECT COUNT(*) FROM orders')==before)
    snapshot=lambda: [scalar('SELECT COUNT(*) FROM '+t) for t in ['orders','order_lines','order_audit']]
    before=snapshot();code,r=request(op,'orders',dict(customer=customer,product=99999,quantity=1))
    after=snapshot()
    check('Откат ошибки FK',before,'Несуществующий product=99999','400; заголовки, строки, аудит без изменений',[code,after],code==400 and before==after)
    code,_=request(op,f'orders/{oid}',dict(status='В производстве'),'PUT')
    audit=sql(f'SELECT order_id,old_status,new_status FROM order_audit WHERE order_id={oid}')[1]
    check('Процедуры и триггеры','Новый заказ',f'PUT order {oid}: В производстве','Документ производства; 2 события',audit,code==200 and scalar(f'SELECT COUNT(*) FROM production_orders WHERE order_id={oid}')=='1' and scalar(f'SELECT COUNT(*) FROM order_audit WHERE order_id={oid}')=='2')
    delete=created[-1]; code,_=request(op,f'orders/{delete}',method='DELETE'); count=scalar(f'SELECT COUNT(*) FROM orders WHERE id={delete}')
    check('CRUD заказа','Создан, прочитан, изменён',f'DELETE новый заказ {delete}','200; заказ удалён',[code,count],code==200 and count=='0')
    before=scalar('SELECT COUNT(*) FROM customers'); imp=subprocess.run(['dotnet','bin/Debug/net10.0/ProductionLab.dll','--import'],capture_output=True,encoding='utf-8')
    check('Повтор импорта',before,'customers.json','6 → 6',(imp.stdout or '').strip(),imp.returncode==0 and before==scalar('SELECT COUNT(*) FROM customers')=='6')
    wrong=scalar('SELECT SUM(n.norm*m.price+k.hours*o.rate_hour) FROM material_norms n JOIN materials m ON m.id=n.material_id JOIN operation_norms k ON k.product_id=n.product_id JOIN operations o ON o.id=k.operation_id WHERE n.product_id=1')
    check('Прямой JOIN — контрпример','5 материалов; 3 операции','Прямой JOIN норм','32569.04 вместо 8809.68',wrong,Decimal(wrong)==Decimal('32569.04'))
    code,out,err=sql('SELECT CURRENT_USER(),CURRENT_ROLE(); SELECT COUNT(*) FROM products;','pp05_reader','Practice05-role')
    denied,out2,err2=sql('UPDATE products SET name=name WHERE id=1','pp05_reader','Practice05-role',True)
    check('Права роли чтения','pp05_reader','SELECT; UPDATE','SELECT разрешён; UPDATE 1142',[out,err2],code==0 and denied!=0 and '1142' in err2)
    code,out,err=sql('UPDATE products SET name=name WHERE id=1; SELECT CURRENT_ROLE();','pp05_writer','Practice05-role')
    check('Роль записи MySQL','pp05_writer','UPDATE без изменения','Разрешено',out,code==0)
    code,out,err=sql('SHOW GRANTS','pp05_owner','Practice05-role')
    check('Административная роль MySQL','pp05_owner','SHOW GRANTS','pp05_admin',out,code==0 and 'pp05_admin' in out)
finally:
    p.terminate();p.wait(timeout=15);output.close()
    (LOG/'http-checks.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),'utf-8')
passed=sum(r['passed'] for r in results)
print(f'TOTAL PASS={passed}; FAIL={len(results)-passed}')
raise SystemExit(0 if passed==len(results) else 1)
