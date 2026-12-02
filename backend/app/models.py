"""Firestore document models; date fields are encoded as ISO strings."""
from datetime import date, datetime, timezone
import secrets

def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

class Record:
    defaults = {}
    date_fields = ()
    datetime_fields = ()
    relations = {}
    def __init__(self, **data):
        self._db = None
        self.id = data.pop('id', None) or (secrets.randbits(52) + 1)
        for k, v in self.defaults.items():
            setattr(self, k, v() if callable(v) else v)
        for k, v in data.items():
            if isinstance(v, str):
                if k in self.date_fields: v = date.fromisoformat(v)
                elif k in self.datetime_fields: v = datetime.fromisoformat(v)
            setattr(self, k, v)
    def __getattr__(self, name):
        if name in self.relations:
            model, field = self.relations[name]
            return self._db.get(globals()[model], getattr(self, field))
        raise AttributeError(name)
    def document(self):
        return {k: v.isoformat() if isinstance(v, (date, datetime)) else v for k, v in vars(self).items() if not k.startswith('_')}

class User(Record):
    collection = 'users'
    defaults = {'created_at': now, 'updated_at': now, 'email': None, 'full_name': None, 'password_hash': None, 'currency': 'VND', 'theme': 'light', 'is_active': True, 'auth_epoch': 0}
    date_fields = ()
    datetime_fields = ('created_at', 'updated_at')
    relations = {}

class Group(Record):
    collection = 'groups'
    defaults = {'created_at': now, 'updated_at': now, 'name': None, 'description': None, 'join_code': None, 'creator_id': None}
    date_fields = ()
    datetime_fields = ('created_at', 'updated_at')
    relations = {'creator': ('User', 'creator_id')}

class GroupMember(Record):
    collection = 'group_members'
    defaults = {'group_id': None, 'user_id': None, 'role': 'member', 'joined_at': now}
    date_fields = ()
    datetime_fields = ('joined_at',)
    relations = {'user': ('User', 'user_id'), 'group': ('Group', 'group_id')}

class JoinRequest(Record):
    collection = 'join_requests'
    defaults = {'group_id': None, 'user_id': None, 'status': 'pending', 'created_at': now, 'reviewed_at': None}
    date_fields = ()
    datetime_fields = ('created_at', 'reviewed_at')
    relations = {'user': ('User', 'user_id'), 'group': ('Group', 'group_id')}

class Category(Record):
    collection = 'categories'
    defaults = {'created_at': now, 'updated_at': now, 'name': None, 'kind': None, 'color': '#64748b', 'icon': '•', 'owner_id': None, 'group_id': None}
    date_fields = ()
    datetime_fields = ('created_at', 'updated_at')
    relations = {}

class Transaction(Record):
    collection = 'transactions'
    defaults = {'created_at': now, 'updated_at': now, 'title': None, 'kind': None, 'amount': None, 'transaction_date': None, 'note': None, 'owner_id': None, 'category_id': None, 'group_id': None}
    date_fields = ('transaction_date',)
    datetime_fields = ('created_at', 'updated_at')
    relations = {'owner': ('User', 'owner_id'), 'category': ('Category', 'category_id')}

class Saving(Record):
    collection = 'savings'
    defaults = {'created_at': now, 'updated_at': now, 'name': None, 'initial_amount': 0, 'current_amount': 0, 'deposit_date': None, 'maturity_date': None, 'expected_interest_rate': 0, 'status': 'active', 'owner_id': None, 'group_id': None, 'manager_name': None, 'manager_id': None, 'closed_date': None}
    date_fields = ('deposit_date', 'maturity_date', 'closed_date')
    datetime_fields = ('created_at', 'updated_at')
    relations = {'owner': ('User', 'owner_id')}

class SavingMovement(Record):
    collection = 'saving_movements'
    defaults = {'saving_id': None, 'kind': None, 'amount': None, 'movement_date': None, 'note': None, 'actor_id': None, 'created_at': now}
    date_fields = ('movement_date',)
    datetime_fields = ('created_at',)
    relations = {}

class Loan(Record):
    collection = 'loans'
    defaults = {'created_at': now, 'updated_at': now, 'kind': None, 'counterparty': None, 'amount': None, 'start_date': None, 'due_date': None, 'interest_rate': 0, 'status': 'active', 'note': None, 'owner_id': None, 'group_id': None}
    date_fields = ('start_date', 'due_date')
    datetime_fields = ('created_at', 'updated_at')
    relations = {'owner': ('User', 'owner_id')}

class FinancialGoal(Record):
    collection = 'financial_goals'
    defaults = {'created_at': now, 'updated_at': now, 'name': None, 'target_amount': None, 'saved_amount': 0, 'target_date': None, 'note': None, 'owner_id': None, 'group_id': None}
    date_fields = ('target_date',)
    datetime_fields = ('created_at', 'updated_at')
    relations = {}

class AuditLog(Record):
    collection = 'audit_logs'
    defaults = {'actor_id': None, 'group_id': None, 'action': None, 'entity_type': None, 'entity_id': None, 'detail': '', 'created_at': now}
    date_fields = ()
    datetime_fields = ('created_at',)
    relations = {'actor': ('User', 'actor_id')}

class CashSnapshot(Record):
    collection = 'cash_snapshots'
    defaults = {'user_id': None, 'group_id': None, 'snapshot_date': None, 'amount': 0, 'note': None, 'created_by': None, 'created_at': now}
    date_fields = ('snapshot_date',)
    datetime_fields = ('created_at',)
    relations = {'user': ('User', 'user_id')}

