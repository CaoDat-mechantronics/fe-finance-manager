import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['DATABASE_BACKEND']='firestore' if os.environ.get('FIRESTORE_EMULATOR_HOST') else 'memory'
os.environ['FAMILY_MONEY_TESTING']='1'
os.environ['SECRET_KEY']='test-only-secret-key-at-least-32-bytes'
os.environ['CORS_ORIGINS']='http://127.0.0.1:45678'
# For emulator runs, use a fresh unique test project; no production credentials.
if os.environ.get('FIRESTORE_EMULATOR_HOST'):
    import uuid
    os.environ['FIREBASE_PROJECT_ID']='demo-fm-'+uuid.uuid4().hex[:12]
