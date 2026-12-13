"""Additional independent SQL checks; all altered norms are rolled back."""
import os, subprocess, json, shutil
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
mysql=os.environ.get('MYSQL_EXE') or shutil.which('mysql')
if not mysql: raise SystemExit('Set MYSQL_EXE to the full path of mysql.exe.')
query="""
SELECT VERSION() mysql_version;
SELECT COUNT(*) customers,MIN(id) first_string_code FROM customers;
SELECT id,name,inn,address FROM customers ORDER BY id;
SELECT * FROM v_product_cost;
SELECT * FROM v_order_cost;
SELECT * FROM production_orders;
SELECT * FROM order_audit ORDER BY id;
SELECT ROUTINE_NAME FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA=DATABASE();
SELECT TRIGGER_NAME FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=DATABASE();
START TRANSACTION;
INSERT INTO operation_norms(product_id,operation_id,hours) VALUES(2,3,0.5);
SELECT material_cost,operation_cost,material_cost+operation_cost total,
 (material_cost=335 AND operation_cost=737.5 AND material_cost+operation_cost=1072.5) two_by_two_pass
 FROM v_product_cost WHERE id=2;
SELECT SUM(n.norm*m.price+k.hours*o.rate_hour) wrong_two_by_two
 FROM material_norms n JOIN materials m ON m.id=n.material_id
 JOIN operation_norms k ON k.product_id=n.product_id JOIN operations o ON o.id=k.operation_id WHERE n.product_id=2;
ROLLBACK;
START TRANSACTION;
UPDATE materials SET price=135.005 WHERE id=2;
SELECT material_cost+operation_cost cost_before_rounding,ROUND(3*(material_cost+operation_cost),2) rounded_once,
 ROUND(3*(material_cost+operation_cost),2)=1492.52 rounding_pass FROM v_product_cost WHERE id=2;
ROLLBACK;
SELECT id,name,material_cost,operation_cost FROM v_product_cost WHERE id=2;
"""
p=subprocess.run([mysql,'-h127.0.0.1','-P33405','-upp05_app','--default-character-set=utf8mb4','--table','pp05_v20','-e',query],env=dict(os.environ,MYSQL_PWD='Practice05-app'),capture_output=True)
Path('logs/sql.txt').write_bytes(p.stdout+p.stderr)
print(p.stdout.decode('utf-8'));print(p.stderr.decode('utf-8'))
raise SystemExit(p.returncode)
