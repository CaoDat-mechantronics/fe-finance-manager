"""Firestore repository. Production never uses SQLite or an in-memory fallback."""
from copy import deepcopy
from functools import lru_cache, wraps
import inspect
import json
import os
from pathlib import Path
from threading import RLock
from typing import get_type_hints
from .config import get_settings
from .models import User, now
from fastapi import HTTPException

class MemoryStore:
    """Explicit test-only adapter, not a production database."""
    def __init__(self): self.data = {}; self.lock = RLock()
    def get(self, table, key, tx=None): return deepcopy(self.data.get((table, key)))
    def find(self, table, filters, tx=None):
        return [deepcopy(v) for (t,k),v in self.data.items() if t == table and all(v.get(f)==x for f,x in filters.items())]
    def run(self, callback):
        with self.lock: return callback(Session(self, True))
    def write(self, changes, tx):
        data = deepcopy(self.data)
        for table, key, value, new in changes:
            if new and (table,key) in data: raise ValueError('ID collision')
            if value is None: data.pop((table,key), None)
            else: data[table,key] = deepcopy(value)
        self.data = data

def load_service_account(cfg):
    """Prefer Render's inline JSON; otherwise load a backend-relative local file."""
    raw = cfg.firebase_service_account_json.strip()
    if not raw:
        path = Path(cfg.firebase_service_account_file).expanduser()
        if not cfg.firebase_service_account_file.strip():
            raise RuntimeError('Set FIREBASE_SERVICE_ACCOUNT_JSON or FIREBASE_SERVICE_ACCOUNT_FILE')
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[1] / path
        try:
            raw = path.read_text(encoding='utf-8-sig')
        except OSError as exc:
            raise RuntimeError('Cannot read Firebase service account file; check FIREBASE_SERVICE_ACCOUNT_FILE') from exc
    try:
        account = json.loads(raw)
    except (ValueError, TypeError):
        raise RuntimeError('Invalid Firebase service account JSON') from None
    if not isinstance(account, dict) or account.get('type') != 'service_account' or not all(account.get(k) for k in ('project_id', 'client_email', 'private_key')):
        raise RuntimeError('Expected a Firebase service account JSON file')
    if cfg.firebase_project_id and cfg.firebase_project_id != account['project_id']:
        raise RuntimeError('Firebase project ID mismatch')
    return account

class FirestoreStore:
    def __init__(self):
        import firebase_admin
        from firebase_admin import credentials, firestore
        cfg = get_settings()
        if os.getenv('FIRESTORE_EMULATOR_HOST'):
            from google.cloud.firestore import Client
            from google.auth.credentials import AnonymousCredentials
            self.client = Client(project=cfg.firebase_project_id or 'demo-family-money', credentials=AnonymousCredentials())
        else:
            account = load_service_account(cfg)
            try: app = firebase_admin.get_app()
            except ValueError: app = firebase_admin.initialize_app(credentials.Certificate(account))
            self.client = firestore.client(app=app)
        self.guard = self.client.collection('_family_money_meta').document('write_guard')
    def get(self, table, key, tx=None):
        snap = self.client.collection(table).document(str(key)).get(transaction=tx)
        return snap.to_dict() if snap.exists else None
    def find(self, table, filters, tx=None):
        from google.cloud.firestore_v1.base_query import FieldFilter
        query = self.client.collection(table)
        # Single indexed equality; remaining predicates are applied in Session.
        if filters:
            field, value = next(iter(filters.items()))
            query = query.where(filter=FieldFilter(field, '==', value))
        return [s.to_dict() for s in query.stream(transaction=tx)]
    def run(self, callback):
        from google.cloud import firestore
        @firestore.transactional
        def work(tx):
            # Serialize low-volume family mutations, including uniqueness checks.
            self.guard.get(transaction=tx)
            return callback(Session(self, tx))
        return work(self.client.transaction())
    def write(self, changes, tx):
        if len(changes)>450: raise HTTPException(400, 'Quá nhiều thay đổi trong một lần lưu')
        for table,key,value,new in changes:
            ref = self.client.collection(table).document(str(key))
            if value is None: tx.delete(ref)
            elif new: tx.create(ref,value)
            else: tx.set(ref,value)
        if changes:
            from google.cloud import firestore
            tx.set(self.guard, {'updated_at':firestore.SERVER_TIMESTAMP})

class Session:
    def __init__(self, store, tx=None):
        self.store=store; self.tx=tx; self.records={}; self.original={}; self.deleted=set(); self.finished=False
    def _attach(self, model, data):
        key=(model.collection,data['id'])
        if key not in self.records:
            obj=model(**data); obj._db=self; self.records[key]=obj; self.original[key]=obj.document()
        return self.records[key]
    def get(self, model, id):
        if id is None: return None
        key=(model.collection,id)
        if key in self.deleted: return None
        if key in self.records: return self.records[key]
        data=self.store.get(model.collection,id,self.tx)
        return self._attach(model,data) if data else None
    def find(self, model, **filters):
        from datetime import date, datetime
        raw={k:v.isoformat() if isinstance(v,(date,datetime)) else v for k,v in filters.items()}
        for data in self.store.find(model.collection,raw,self.tx): self._attach(model,data)
        return [o for key,o in self.records.items() if key[0]==model.collection and key not in self.deleted and all(getattr(o,k)==v for k,v in filters.items())]
    def first(self,model,**filters): return next(iter(self.find(model,**filters)),None)
    def add(self,obj):
        key=(obj.collection,obj.id); obj._db=self; self.records[key]=obj; self.original[key]=None
    def add_all(self,objs):
        for obj in objs: self.add(obj)
    def delete(self,obj): self.deleted.add((obj.collection,obj.id))
    def flush(self): pass
    def refresh(self,obj): pass
    def close(self): pass
    def commit(self):
        # Existing handlers call commit; writes are delayed until all reads finish.
        if self.tx is None: raise RuntimeError('Use @atomic or store.run for writes')
    def finish(self):
        changes=[]
        for key,obj in self.records.items():
            prev=self.original[key]
            if key in self.deleted:
                if prev is not None: changes.append((*key,None,False))
            elif obj.document()!=prev:
                if prev is not None and hasattr(obj,'updated_at'): obj.updated_at=now()
                changes.append((*key,obj.document(),prev is None))
        self.store.write(changes,self.tx)

@lru_cache
def get_store():
    if get_settings().database_backend=='memory':
        if os.environ.get('FAMILY_MONEY_TESTING')!='1': raise RuntimeError('Memory adapter is test-only')
        return MemoryStore()
    return FirestoreStore()

def get_db(): return Session(get_store())

def atomic(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        bound=inspect.signature(fn).bind(*args, **kwargs)
        db=bound.arguments['db']
        def run(session):
            call=dict(bound.arguments); call['db']=session
            if 'current_user' in call:
                from .sessions import LoginSession, active
                sid=call['current_user']._session_id
                user=session.get(User,call['current_user'].id)
                if not active(session.get(LoginSession,sid),user): raise HTTPException(401,'Phiên đăng nhập không hợp lệ')
                user._session_id=sid
                call['current_user']=user
            result=fn(**call)
            # Materialize response-model relationships before transaction writes.
            if hasattr(result,'relations'):
                for attr in result.relations: getattr(result,attr)
            session.finish()
            return result
        return db.store.run(run)
    # FastAPI evaluates annotations using wrapper globals; resolve them now.
    hints=get_type_hints(fn)
    wrapped.__signature__=inspect.signature(fn).replace(parameters=[p.replace(annotation=hints.get(p.name,p.annotation)) for p in inspect.signature(fn).parameters.values()],return_annotation=hints.get('return',inspect.signature(fn).return_annotation))
    return wrapped
