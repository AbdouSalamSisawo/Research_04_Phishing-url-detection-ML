import sys, json, warnings; warnings.filterwarnings('ignore')
from pathlib import Path
import numpy as np, pandas as pd
R=Path(sys.argv[1]); sys.path.insert(0,str(R))
from threatlens_features import feature_extractor as fx, explanation_service as ex
from sklearn.ensemble import HistGradientBoostingClassifier as H, RandomForestClassifier as RF
from sklearn.pipeline import Pipeline
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import average_precision_score as ap, brier_score_loss
d=pd.read_parquet(R/'data/processed/phishing_urls_clean.parquet')
d=d[d.columns[:4]]; print(d.shape, list(d.columns))
d=d.iloc[:11203] if len(d)>11203 else d
X=pd.DataFrame([fx.extract_features(u) for u in d.url],columns=list(fx.FEATURE_NAMES)).astype(float)
y=d.label.to_numpy(); g=d.domain.to_numpy()
dev,te=next(StratifiedGroupKFold(5,shuffle=True,random_state=42).split(X,y,g))
bp=pd.read_csv(R/'reports/tables/t13_tuning_summary.csv').set_index('model').best_params
h=H(random_state=42,early_stopping=False,**json.loads(bp['hist_gradient_boosting'])).fit(X.iloc[dev],y[dev])
rf=RF(random_state=42,n_jobs=-1,**json.loads(bp['random_forest'])).fit(X.iloc[dev],y[dev])
Xt,yt,gt=X.iloc[te],y[te],g[te]
p=h.predict_proba(Xt)[:,1]; q=rf.predict_proba(Xt)[:,1]
print('v3 rebuilt PR-AUC %.6f recall %.6f brier %.6f | RF %.6f'%(ap(yt,p),((p>=.5)&(yt==1)).sum()/(yt==1).sum(),brier_score_loss(yt,p),ap(yt,q)))
rng=np.random.default_rng(0); u=np.unique(gt); ix={k:np.where(gt==k)[0] for k in u}; D=[]
for _ in range(1000):
    s=np.concatenate([ix[k] for k in rng.choice(u,len(u))]); D.append(ap(yt[s],p[s])-ap(yt[s],q[s]))
print('paired cluster bootstrap HGB-RF PR-AUC diff 95%%: %.4f..%.4f'%tuple(np.percentile(D,[2.5,97.5])))
# path attribution vs SHAP
import shap
e=shap.TreeExplainer(h); n=300; A=e.shap_values(Xt.iloc[:n],check_additivity=False)
raw=h.decision_function(Xt.iloc[:n]); print('TreeSHAP additivity max err (log-odds)',np.abs(A.sum(1)+np.ravel(e.expected_value)[0]-raw).max())
pipe=Pipeline([('clf',h)]); O=np.zeros((n,57)); err=[]
for i in range(n):
    b,c=ex.contributions_for_boosting(pipe,Xt.iloc[i].to_numpy())
    for k,v in c.items(): O[i,list(fx.FEATURE_NAMES).index(k)]=v
    err.append(abs(b+sum(c.values())-raw[i]))
print('path additivity max err (unrounded log-odds)',max(err),'bias diff vs TreeSHAP',abs(b-np.ravel(e.expected_value)[0]))
try:
    P=e.shap_values(Xt.iloc[:n],approximate=True,check_additivity=False); print('max |ours - shap approximate(Saabas)|',np.abs(P-O).max())
except Exception as z: print('approx failed',repr(z)[:200])
top=lambda M:np.argmax(np.abs(M),1); print('top-1 feature agreement path vs TreeSHAP',(top(O)==top(A)).mean())
t3=lambda M:np.argsort(-np.abs(M),1)[:,:3]; print('top-3 overlap',np.mean([len(set(a)&set(b))/3 for a,b in zip(t3(O),t3(A))]),'sign agree top3',np.mean([np.mean(np.sign(O[i,t3(O)[i]])==np.sign(A[i,t3(O)[i]])) for i in range(n)]))
# PSL grouping
import tldextract
T=tldextract.TLDExtract(suffix_list_urls=(),include_psl_private_domains=True); T0=tldextract.TLDExtract(suffix_list_urls=())
from urllib.parse import urlsplit
host=[(urlsplit(x if '://' in x else 'http://'+x).hostname or '') for x in d.url]
for nm,t in(('ICANN PSL',T0),('PSL incl private',T)):
    k=np.array([(lambda r:(r.domain+'.'+r.suffix) if r.suffix else h_)(t(h_)) for h_ in host])
    sh=np.isin(k[te],k[dev]); print(nm,'groups',len(set(k)),'vs',len(set(g)),'| test URLs whose PSL domain is in dev',sh.sum(),'domains',len(set(k[te][sh])))
    if sh.any(): print('   PR-AUC excluding them %.4f'%ap(yt[~sh],p[~sh]))
# registrable domains that pool hosting platforms
vc=d[d.label==1].domain.value_counts().head(12); print('top phishing domains',vc.to_dict())
print('mixed-label domains',int((d.groupby('domain').label.nunique()>1).sum()))
fp=((p>=.5)&(yt==0)).sum()/(yt==0).sum(); tp=((p>=.5)&(yt==1)).sum()/(yt==1).sum()
for b in(.1,.01,.001): print('base rate',b,'precision %.4f'%(tp*b/(tp*b+fp*(1-b))))
path=np.array([urlsplit(x).path.strip('/')=='' and not urlsplit(x).query for x in d.url]); print('bare home page share legit/phish',path[y==0].mean(),path[y==1].mean())
