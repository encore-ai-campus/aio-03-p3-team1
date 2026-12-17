"""Optional paid integration reproduction using public notices and synthetic conditions.
Production authentication and conversation persistence are not exercised.
"""
import sys,json,time
from pathlib import Path
backend_root = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(backend_root))
import argparse
parser = argparse.ArgumentParser(description="Optional paid integration verification with synthetic users and public notices")
parser.add_argument("--run-live", action="store_true", help="Explicitly allow real OpenAI calls and public-notice DB reads")
parser.add_argument("--output-dir", help="Directory for fresh run results; defaults to an OS temp directory")
args = parser.parse_args()
if not args.run_live:
    parser.error("Use --run-live only when the required backend/.env and paid API access are available")

import tempfile
output_dir = Path(args.output_dir) if args.output_dir else Path(tempfile.mkdtemp(prefix="jupjup-chat-verification-"))
output_dir.mkdir(parents=True, exist_ok=True)
print("OUTPUT_DIRECTORY", str(output_dir), flush=True)

from app.main import create_app
from app.core.config import Settings
from app.core.database import Database
from app.features.benefits.repository import PostgresBenefitCatalog
from app.features.benefits.hybrid import HybridSearch
from app.features.benefits.embeddings import Embedder
from tests.test_api import OWNER,AUTH,TestApiClient
from tests.test_consultation_chat import TurnRepository

try:
 s=Settings(_env_file=backend_root / ".env")
except Exception:
 parser.error("Invalid backend/.env configuration; exception details omitted")
missing=[name for name in ("database_url","openai_api_key","openai_model") if not getattr(s,name)]
if missing:parser.error("Required settings missing: " + ", ".join(missing))
repo=TurnRepository()
client=TestApiClient(create_app(settings=s,repository=repo,
 benefits=PostgresBenefitCatalog(Database(s),HybridSearch(s,Embedder(s))),authenticator=lambda token:OWNER))
report={"authentication":"test-fixture-only","persistence":"in-memory-only","catalog":"real-public-notice-db","model":"real-OpenAI","steps":[]}
start=time.monotonic()
def send(message,previous=None):
 payload={"message":message}
 if previous:payload['previous_turn_id']=previous['turn_id']
 else:payload['confirmed_conditions']={}
 response=client.post('/api/v1/consultations/turns',json=payload,headers=AUTH)
 if response.status_code!=201:raise RuntimeError('chat HTTP '+str(response.status_code))
 data=response.json()
 report['steps'].append({"input":message,"kind":data['kind'],"turn_id":data['turn_id'],"total_count":data.get('total_count'),"candidate_count":len((data.get('result') or {}).get('candidates',[]))})
 print(json.dumps(report['steps'][-1],ensure_ascii=False),flush=True)
 return data
try:
 intro=send('29살 관악구 구직자예요')
 assert intro['kind']=='clarification','Introduction should ask topic'
 turn=send('취업 훈련 지원이요',intro)
 for _ in range(2):
  if turn['kind']=='results':break
  turn=send('아무거나 보여줘',turn)
 assert turn['kind']=='results','Expected results after show-now'
 assert (turn.get('result') or {}).get('candidates'),'Expected real candidates'
 follow=send('첫 번째 공고의 신청 방법은?',turn)
 assert follow['kind']=='follow_up','Expected grounded follow-up'
 count=send('6개밖에 없는 거야?',follow)
 assert count['kind']=='follow_up','Expected result-count follow-up'
 response=client.get('/api/v1/consultations/turns/'+turn['turn_id']+'/benefits?kind=personal&page=1&page_size=20',headers=AUTH)
 assert response.status_code==200,'Explore endpoint failed'
 data=response.json()
 report['explore']={key:data.get(key) for key in ('total','total_count','conditions','search_topic')}
 report['explore']['item_count']=len(data.get('items',[]))
 assert report['explore']['item_count']>0,'Explore should preserve search results'
 report['passed']=True
except Exception as error:
 report['passed']=False;report['error_type']=type(error).__name__;report['error']='Verification did not complete; exception details omitted'
report['elapsed_seconds']=round(time.monotonic()-start,2)
(output_dir / 'chat-flow-checks.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:report.get(k) for k in ('passed','elapsed_seconds','error_type','error','explore')},ensure_ascii=False),flush=True)
