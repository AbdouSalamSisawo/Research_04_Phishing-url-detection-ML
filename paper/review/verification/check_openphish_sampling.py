import sys,json,warnings,re,urllib.request; warnings.filterwarnings('ignore')
from pathlib import Path
import numpy as np,pandas as pd
R=Path(sys.argv[1]); sys.path.insert(0,str(R))
from threatlens_features import feature_extractor as fx, explanation_service as ex
from sklearn.ensemble import HistGradientBoostingClassifier as H
from sklearn.pipeline import Pipeline
from sklearn.model_selection import StratifiedGroupKFold
N=list(fx.FEATURE_NAMES); d=pd.read_parquet(R/'data/processed/phishing_urls_clean.parquet').iloc[:11203]
F=lambda us:pd.DataFrame([fx.extract_features(u) for u in us],columns=N).astype(float)
X=F(d.url);y=d.label.to_numpy();dev,te=next(StratifiedGroupKFold(5,shuffle=True,random_state=42).split(X,y,d.domain))
bp=json.loads(pd.read_csv(R/'reports/tables/t13_tuning_summary.csv').set_index('model').best_params['hist_gradient_boosting'])
h=H(random_state=42,early_stopping=False,**bp).fit(X.iloc[dev],y[dev])
rd=lambda f:[l.strip() for l in open(R/'data/raw'/f,encoding='utf8') if l.strip().startswith('http')]
dom=lambda u:fx.parse_url(u).registrable_domain.lower(); cd=set(d.domain)
def ok(u):
    try: fx.parse_url(u); return len(u)<=2048
    except Exception: return False
def rec(us): return h.predict_proba(F(us))[:,1]>=.5
old=[u for u in dict.fromkeys(rd('openphish_feed.txt')) if ok(u)]; print('October snapshot recall',rec(old).mean(),len(old))
nc=[u for u in old if dom(u) not in cd]; print(' corpus domains removed',rec(nc).mean(),len(nc)); inc=[u for u in old if dom(u) in cd]
if inc: print(' on corpus domains only',rec(inc).mean(),len(inc))
def cap(us,k=3):
    c={};o=[]
    for u in us:
        c[dom(u)]=c.get(dom(u),0)+1
        if c[dom(u)]<=k:o.append(u)
    return o
cc=cap(nc); r=rec(cc); print(' + cap 3/domain',r.mean(),int(r.sum()),len(cc)); print(' domains in snapshot',len({dom(u) for u in old}),'top',pd.Series([dom(u) for u in old]).value_counts().head(5).to_dict())
for f in('openphish_fresh_v5.txt','openphish_train_v6.txt'):
    us=rd(f); r=rec(us); print(f,r.mean(),len(us),'| len median',np.median([len(u) for u in us]),'| bare home page',np.mean([re.fullmatch(r'https?://[^/?#]+/?',u) is not None for u in us]))
    if 'fresh' in f:
        b=np.array([re.fullmatch(r'https?://[^/?#]+/?',u) is not None for u in us]); print('  recall bare/other',r[b].mean(),r[~b].mean())
print('old: len median',np.median([len(u) for u in old]),'bare',np.mean([re.fullmatch(r'https?://[^/?#]+/?',u) is not None for u in old]))
# claims in error analysis
def fixed(model,preds):
    o=[]
    for it in preds:
        n=it[0].nodes;e=n['value'].astype(float).copy();c=n['count'].astype(float)
        for k in np.argsort(-n['depth'].astype(np.int64),kind='stable'):
            if n['is_leaf'][k]==0:
                l,q=n['left'][k],n['right'][k];e[k]=(e[l]*c[l]+e[q]*c[q])/(c[l]+c[q])
        o.append(e)
    return o
def old_sort(model,preds):
    """The code as it shipped before 2026-12-16: the uint32 depth is negated without a cast, so the root is visited first."""
    out=[]
    for it in preds:
        n=it[0].nodes; e=n['value'].astype(float).copy(); c=n['count'].astype(float)
        for k in np.argsort(-n['depth'],kind='stable'):
            if n['is_leaf'][k]==0:
                l,r=n['left'][k],n['right'][k]; e[k]=(e[l]*c[l]+e[r]*c[r])/(c[l]+c[r])
        out.append(e)
    return out
orig=old_sort
for u in [x.replace('hxxps','https').replace('[.]','.') for x in ('hxxps://google-apps[.]cz/','hxxps://jagex[.]nu','hxxps://cdek[.]center')]:
    for nm,f in(('shipped',orig),('fixed',fixed)):
        ex._boosting_expected_values=f;b,c=ex.contributions_for_boosting(Pipeline([('clf',h)]),F([u]).iloc[0].to_numpy()); print(u.replace('.','[.]').replace('http','hxxp'),nm,'bias %.2f'%b,[(k,round(v,2)) for k,v in sorted(c.items(),key=lambda t:-abs(t[1]))[:4]])
