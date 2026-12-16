import sys, json, warnings; warnings.filterwarnings('ignore')
from pathlib import Path
import numpy as np, pandas as pd, shap, joblib
R=Path(sys.argv[1]); sys.path.insert(0,str(R))
from threatlens_features import feature_extractor as fx, explanation_service as ex
from sklearn.ensemble import HistGradientBoostingClassifier as H
from sklearn.pipeline import Pipeline
from sklearn.model_selection import StratifiedGroupKFold
N=list(fx.FEATURE_NAMES)
d=pd.read_parquet(R/'data/processed/phishing_urls_clean.parquet').iloc[:11203]
X=pd.DataFrame([fx.extract_features(u) for u in d.url],columns=N).astype(float); y=d.label.to_numpy()
dev,te=next(StratifiedGroupKFold(5,shuffle=True,random_state=42).split(X,y,d.domain))
bp=json.loads(pd.read_csv(R/'reports/tables/t13_tuning_summary.csv').set_index('model').best_params['hist_gradient_boosting'])
h=H(random_state=42,early_stopping=False,**bp).fit(X.iloc[dev],y[dev])
def fixed(model,preds):
    out=[]
    for it in preds:
        n=it[0].nodes; e=n['value'].astype(float).copy(); c=n['count'].astype(float)
        for k in np.argsort(-n['depth'].astype(np.int64),kind='stable'):
            if n['is_leaf'][k]==0:
                l,r=n['left'][k],n['right'][k]; e[k]=(e[l]*c[l]+e[r]*c[r])/(c[l]+c[r])
        out.append(e)
    return out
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
def run(m,Z,f):
    ex._boosting_expected_values=f; O=np.zeros((len(Z),57)); p=Pipeline([('clf',m)])
    for i in range(len(Z)):
        b,c=ex.contributions_for_boosting(p,Z.iloc[i].to_numpy())
        for k,v in c.items(): O[i,N.index(k)]=v
    return b,O
def report(m,name,Ztr,Zte):
    n=m._predictors[0][0].nodes; print('\n==',name,'depth dtype',n['depth'].dtype,'order start (depths)',n['depth'][np.argsort(-n['depth'],kind='stable')][:4])
    b0,O0=run(m,Zte,orig); b1,O1=run(m,Zte,fixed); raw=m.decision_function(Zte)
    print('mean raw score on training',m.decision_function(Ztr).mean(),'| bias as shipped',b0,'| bias fixed',b1)
    print('additivity err shipped/fixed',np.abs(b0+O0.sum(1)-raw).max(),np.abs(b1+O1.sum(1)-raw).max())
    _,T0=run(m,Ztr.sample(400,random_state=0),orig); _,T1=run(m,Ztr.sample(400,random_state=0),fixed)
    print('max |mean contribution| on 400 training rows shipped/fixed',np.abs(T0.mean(0)).max(),np.abs(T1.mean(0)).max())
    e=shap.TreeExplainer(m); A=e.shap_values(Zte,check_additivity=False); P=e.shap_values(Zte,approximate=True,check_additivity=False)
    print('max|fixed - shap Saabas|',np.abs(O1-P).max(),' max|shipped - shap Saabas|',np.abs(O0-P).max(),'TreeSHAP base',np.ravel(e.expected_value)[0])
    top=lambda M:np.argmax(np.abs(M),1); t3=lambda M:np.argsort(-np.abs(M),1)[:,:3]
    ov=lambda a,b:np.mean([len(set(i)&set(j))/3 for i,j in zip(t3(a),t3(b))])
    print('top1 shipped=fixed',(top(O0)==top(O1)).mean(),'top3 overlap',ov(O0,O1),'| sign changes among shipped top3',np.mean([np.mean(np.sign(O0[i,t3(O0)[i]])!=np.sign(O1[i,t3(O0)[i]])) for i in range(len(O0))]))
    print('fixed vs TreeSHAP top1',(top(O1)==top(A)).mean(),'top3',ov(O1,A))
    print('most common top1 shipped',pd.Series([N[i] for i in top(O0)]).value_counts().head(3).to_dict(),'fixed',pd.Series([N[i] for i in top(O1)]).value_counts().head(3).to_dict())
report(h,'v3 evaluation model',X.iloc[dev],X.iloc[te].iloc[:500])
try:
    m=joblib.load(sys.argv[2]); m=m.steps[-1][1] if hasattr(m,'steps') else m; print('deployed iterations',m.n_iter_); report(m,'DEPLOYED v5 artefact',X,X.iloc[te].iloc[:500])
except Exception as z: print('deployed load failed',repr(z)[:300])
