"""Optional one-way import. SQLite is read-only and never used by the running API."""
import argparse
import sqlite3
from pathlib import Path
from app import models

MODELS = [models.User, models.Group, models.GroupMember, models.JoinRequest,
          models.Category, models.Transaction, models.Saving, models.SavingMovement,
          models.Loan, models.FinancialGoal, models.AuditLog, models.CashSnapshot]

def read_source(path):
    rows = []
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as conn:
        conn.row_factory=sqlite3.Row
        tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for model in MODELS:
            if model.collection not in tables:
                if model is models.CashSnapshot: continue
                raise ValueError('Missing table: '+model.collection)
            for row in conn.execute(f'SELECT * FROM {model.collection}'):
                data=dict(row)
                if model is models.User: data['is_active']=bool(data['is_active'])
                if model is models.Saving:
                    data['manager_id']=data.get('manager_id') or data['owner_id']
                    data.setdefault('closed_date',None)
                if not isinstance(data.get('id'),int) or not 0<data['id']<2**53:
                    raise ValueError('Invalid numeric ID in '+model.collection)
                doc=model(**data).document()
                rows.append((model.collection,str(doc['id']),doc))
    return rows

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sqlite_file',type=Path)
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--confirm-project',default='')
    args=parser.parse_args()
    rows=read_source(args.sqlite_file)
    for model in MODELS: print(model.collection, sum(t==model.collection for t,_,_ in rows))
    if not args.apply:
        print('DRY RUN: no Firebase connection or writes.'); return
    from app.database import get_store, FirestoreStore
    store=get_store()
    if not isinstance(store,FirestoreStore) or args.confirm_project!=store.client.project:
        raise SystemExit('Use --confirm-project with the exact destination Firebase project ID.')
    expected={(t,k):d for t,k,d in rows}
    existing=set()
    # Only allow a blank target or exact documents from an earlier interrupted import.
    for model in MODELS:
        for snapshot in store.client.collection(model.collection).stream():
            key=(model.collection,snapshot.id)
            if key not in expected or snapshot.to_dict()!=expected[key]:
                raise SystemExit('Destination is not empty or does not match source; no writes made.')
            existing.add(key)
    pending=[(t,k,d) for t,k,d in rows if (t,k) not in existing]
    for i in range(0,len(pending),200):
        batch=store.client.batch()
        for t,k,d in pending[i:i+200]: batch.create(store.client.collection(t).document(k),d)
        batch.commit()
    print(f'Imported {len(pending)} new documents; {len(existing)} already matched. Verify in Firestore before switching traffic.')
if __name__=='__main__': main()
