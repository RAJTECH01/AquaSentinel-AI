"""CPU feasibility comparison; never writes serving artifacts or tunes on external labels."""
import argparse
import hashlib
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import time

os.environ.setdefault('TABPFN_DISABLE_TELEMETRY', '1')
os.environ.setdefault('DO_NOT_TRACK', '1')
import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, roc_auc_score
from train_v4 import development
from train_v5 import fit, reliability
from train import metrics
from external_validate import extract, pair
from explain import extended
from prediction import artifact, features, visits
from phase9 import forecast


def measure(y, p, threshold):
    return dict(**metrics(y,p,threshold), **reliability(y,p),
                accuracy=float(accuracy_score(y,p>=threshold)), roc_auc=float(roc_auc_score(y,p)), threshold=threshold)


def main(args):
    import torch
    torch.set_num_threads(2)
    groups,pairs = development()
    x,year,y,_ = zip(*pairs)
    x,year,y = np.array(x,float),np.array(year),np.array(y)
    rng = np.random.default_rng(42)
    train = np.flatnonzero(year<2023)
    train = np.sort(rng.choice(train,min(args.context,len(train)),replace=False))
    valid = np.flatnonzero(year==2023)
    valid = np.sort(rng.choice(valid,min(256,len(valid)),replace=False))
    origins,_ = extract(2023,Path(args.pdf23)); targets,_ = extract(2024,Path(args.pdf24))
    pairs_external,_ = pair(origins,targets,visits())
    xx=np.array([extended(features([r]),[r]) for r,_ in pairs_external],float)
    yy=np.array([r['NO3']>45 for _,r in pairs_external],int)
    imputer=SimpleImputer(strategy='median',keep_empty_features=True).fit(x[train])
    xt,xv,xe=map(imputer.transform,(x[train],x[valid],xx))
    output=Path(args.output); output.mkdir(parents=True,exist_ok=True)
    spec=dict(protocol='CPU feasibility, known external cohort; not a new blind holdout',seed=42,
              context=len(train),validation=len(valid),external=len(yy),
              train_target_years=sorted(set(year[train].tolist())),validation_target_year=2023,
              training_index_sha256=hashlib.sha256(train.tobytes()).hexdigest(),
              v5_training_context='Frozen V5 used all 14481 development pairs; unequal to resource-capped candidates',
              versions={n:metadata.version(n) for n in ('numpy','scikit-learn','torch','tabicl','tabpfn')})
    (output/'protocol.json').write_text(json.dumps(spec,indent=2))
    if args.model=='v5':
        model=artifact('v5'); started=time.perf_counter()
        p=np.array([forecast(model,[None if np.isnan(a) else float(a) for a in v]) for v in xx]); elapsed=time.perf_counter()-started
        result=dict(status='completed',metrics=measure(yy,p,model['cutoff']),predict_seconds=elapsed)
    else:
        if args.model in ('hist','xgboost'):
            models=fit(xt,y[train]); model=models[args.model=='xgboost']
        elif args.model=='tabicl':
            from tabicl import TabICLClassifier
            model=TabICLClassifier(n_estimators=1,device='cpu',n_jobs=2,random_state=42,
                checkpoint_version='tabicl-classifier-v2-20260212.ckpt')
        else:
            from tabpfn import TabPFNClassifier
            from tabpfn.constants import ModelVersion
            model=TabPFNClassifier.create_default_for_version(ModelVersion.V2,device='cpu',n_estimators=1,random_state=42)
        started=time.perf_counter(); model.fit(xt,y[train]); fit_seconds=time.perf_counter()-started
        pv=model.predict_proba(xv)[:,1]
        # Choose on validation only, before external predictions.
        candidates=[(metrics(y[valid],pv,t)['f1'],t) for t in np.arange(.1,.81,.01)
                    if metrics(y[valid],pv,t)['recall']>=.8]
        threshold=max(candidates)[1] if candidates else .1
        started=time.perf_counter(); p=model.predict_proba(xe)[:,1]; elapsed=time.perf_counter()-started
        result=dict(status='completed',metrics=measure(yy,p,threshold),fit_seconds=fit_seconds,
                    predict_seconds=elapsed,validation=measure(y[valid],pv,threshold),
                    calibration='Raw probabilities; calibration comparison pending')
    import psutil
    memory=psutil.Process().memory_info()
    result.update(model=args.model,context=14481 if args.model=='v5' else spec['context'],peak_memory_bytes=getattr(memory,'peak_wset',memory.rss))
    (output/(args.model+'.json')).write_text(json.dumps(result,indent=2,allow_nan=False))
    np.savez(output/(args.model+'-predictions.npz'),y=yy,p=p)
    print(json.dumps(result),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--model',choices=['v5','hist','xgboost','tabicl','tabpfn'],required=True)
    parser.add_argument('--context',type=int,default=1000)
    parser.add_argument('--pdf23',required=True); parser.add_argument('--pdf24',required=True)
    parser.add_argument('--output',required=True)
    main(parser.parse_args())
