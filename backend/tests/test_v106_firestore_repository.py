from datetime import date
from fastapi.testclient import TestClient
from app.main import app

def register(client,email):
    r=client.post('/api/auth/register',json={'email':email,'full_name':'Test Firebase','password':'Secure@123'})
    assert r.status_code==201,r.text
    assert 'password_hash' not in r.json()['user']
    return {'Authorization':'Bearer '+r.json()['access_token']}

def test_category_isolation_and_cash_snapshot_upsert():
    with TestClient(app) as client:
        a=register(client,'v106_a@example.com'); b=register(client,'v106_b@example.com')
        cat=next(c for c in client.get('/api/finance/categories',headers=a).json() if c['kind']=='expense')
        tx={'title':'Unauthorized','kind':'expense','amount':1000,'transaction_date':date.today().isoformat(),'category_id':cat['id']}
        assert client.post('/api/finance/transactions',headers=b,json=tx).status_code==403
        today=date.today().isoformat()
        for amount in [1000,2000]:
            assert client.post('/api/cash/snapshots',headers=a,json={'snapshot_date':today,'entries':[{'amount':amount}]}).status_code==201
        rows=client.get('/api/cash/snapshots',headers=a).json()
        assert len(rows)==1 and rows[0]['amount']==2000
        assert client.get('/api/cash/snapshots',headers=b).json()==[]
        assert client.delete(f'/api/cash/snapshots/{rows[0]["id"]}',headers=b).status_code==403

def test_failed_group_snapshot_batch_has_no_partial_write():
    with TestClient(app) as client:
        h=register(client,'v106_rollback@example.com')
        group=client.post('/api/groups',headers=h,json={'name':'Rollback group'}).json()
        me=client.get('/api/auth/me',headers=h).json()['id']
        r=client.post('/api/cash/snapshots',headers=h,json={'snapshot_date':date.today().isoformat(),'group_id':group['id'],'entries':[{'user_id':me,'amount':123},{'user_id':-1,'amount':456}]})
        assert r.status_code==400
        assert client.get(f'/api/cash/snapshots?group_id={group["id"]}',headers=h).json()==[]

def test_ready_and_cors_reject_unknown_origin():
    with TestClient(app) as client:
        assert client.get('/ready').status_code==200
        r=client.options('/api/auth/login',headers={'Origin':'https://untrusted.example','Access-Control-Request-Method':'POST'})
        assert r.status_code==400
        assert 'access-control-allow-origin' not in r.headers
