"""CPU LoRA with a frozen Q4 backbone and a rank-eight FP32 output update."""
import os
os.environ["OPENBLAS_NUM_THREADS"]="4"
import gguf,json,shutil,struct,sys,time
from pathlib import Path
import numpy as np
from ticketfit import D,MODEL,cache,encode,examples

def collect():
    import llama_cpp as l
    llm=l.Llama(model_path=str(MODEL),vocab_only=True,verbose=False)
    parts=[]
    for split in ("train","test"):
        rows=[]
        for m in examples(split):
            tokens,_=encode(llm,m)
            file=cache(tokens)
            deadline=time.time()+1200
            while not file.exists():
                if time.time()>deadline: raise TimeoutError(file)
                time.sleep(3)
            with np.load(file) as r:rows.append((r["x"],r["y"]))
        parts.append(tuple(map(np.concatenate,zip(*rows))))
    return parts

def weights():
    g=gguf.GGUFReader(MODEL)
    assert not any(t.name=="output.weight" for t in g.tensors)
    t=next(t for t in g.tensors if t.name=="token_embd.weight")
    for i in range(0,len(t.data),2048):
        yield i,gguf.quants.dequantize(t.data[i:i+2048],t.tensor_type)

def scores(x,ids):
    # All non-target vocabulary rows have zero delta. Cache their exact softmax contribution.
    base=np.empty((len(x),len(ids)),np.float32)
    other=np.full(len(x),-np.inf,np.float32)
    best=other.copy()
    for i,w in weights():
        z=x@w.T
        cols=np.flatnonzero((ids>=i)&(ids<i+len(w)))
        base[:,cols]=z[:,ids[cols]-i]
        z[:,ids[cols]-i]=-np.inf
        mx=z.max(axis=1)
        best=np.maximum(best,mx)
        z-=mx[:,None]
        other=np.logaddexp(other,mx+np.log(np.exp(z,out=z).sum(axis=1)))
        if i%32768==0:print("vocabulary",i,flush=True)
    return base,other,best

def fit():
    train,test=collect()
    n=len(train[1])
    x=np.concatenate([train[0],test[0]])
    y=np.concatenate([train[1],test[1]])
    ids=np.unique(y[:n])
    # Test-only targets are gathered for evaluation, never updated.
    all_ids=np.union1d(ids,y[n:])
    yi=np.searchsorted(all_ids,y)
    active=np.searchsorted(all_ids,ids)
    print("train tokens",n,"test tokens",len(y)-n,"active rows",len(ids),flush=True)
    base,other,best=scores(x,all_ids)
    rng=np.random.default_rng(42)
    rank=8
    A=rng.normal(0,.002,(x.shape[1],rank)).astype("f")
    B=np.zeros((rank,len(active)),dtype="f")
    def report(z,idx):
        labels=yi[idx]
        loss=np.logaddexp(np.logaddexp.reduce(z,axis=1),other[idx])-z[np.arange(len(labels)),labels]
        accuracy=((z.argmax(1)==labels)&(z.max(1)>best[idx])).mean()
        return dict(nll=float(loss.mean()),accuracy=float(accuracy))
    metrics={"original":report(base[n:],slice(n,None))}
    print(metrics,flush=True)
    if not 0<metrics["original"]["nll"]<12:raise ValueError("check embedding scale")
    moments=[(np.zeros_like(t),np.zeros_like(t)) for t in (A,B)]
    step=0
    for epoch in range(5):
        for batch in np.array_split(rng.permutation(n),max(1,n//64)):
            step+=1
            h=x[batch]@A
            z=base[batch].copy()
            z[:,active]+=h@B
            mx=np.maximum(z.max(1),other[batch])
            p=np.exp(z-mx[:,None])
            p/=(p.sum(1)+np.exp(other[batch]-mx))[:,None]
            p[np.arange(len(batch)),yi[batch]]-=1
            d=p[:,active]/len(batch)
            grads=(x[batch].T@(d@B.T),h.T@d)
            for param,grad,(m,v),lr in zip((A,B),grads,moments,(.00032,.003)):
                m*=.9
                m+=.1*grad
                v*=.999
                v+=.001*grad**2
                param-=lr*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-8)
        z=base[:n].copy()
        z[:,active]+=x[:n]@A@B
        print("epoch",epoch+1,report(z,slice(n)),flush=True)
    np.savez(D/"lora.npz",A=A,B=B,ids=ids)
    z=base[n:].copy()
    z[:,active]+=x[n:]@A@B
    metrics["adapted"]=report(z,slice(n,None))
    print(metrics,flush=True)
    (D/"metrics.json").write_text(json.dumps(metrics,indent=2))

def export(adapter):
    with np.load(adapter,allow_pickle=False) as r:
        A,B,ids=r["A"],r["B"],r["ids"]
    g=gguf.GGUFReader(MODEL)
    # Preserve every original tensor and metadata byte. Untie only the output head.
    last=g.tensors[-1].field
    end=last.offset+sum(p.nbytes for p in last.parts)
    assert end<=g.data_offset<end+32
    offset=MODEL.stat().st_size-int(g.data_offset)
    name=b"output.weight"
    out=D/"ticketbot.gguf"
    with MODEL.open("rb") as src,out.open("wb") as dst:
        header=bytearray(src.read(end))
        struct.pack_into("<Q",header,8,len(g.tensors)+1)
        dst.write(header)
        dst.write(struct.pack("<Q",len(name))+name+struct.pack("<IQQIQ",2,3072,128256,1,offset))
        dst.write(bytes(-dst.tell()%32))
        src.seek(g.data_offset)
        shutil.copyfileobj(src,dst,4*1024*1024)
        for i,w in weights():
            j=np.flatnonzero((ids>=i)&(ids<i+len(w)))
            if len(j): w[ids[j]-i]+=B[:,j].T@A.T
            dst.write(w.astype("<f2").tobytes())
    check=gguf.GGUFReader(out)
    assert check.tensors[-1].name=="output.weight" and check.tensors[-1].data.shape==(128256,3072)
    print("exported",out.stat().st_size,flush=True)

if __name__=="__main__":
    if "--export-only" not in sys.argv and "--bundled" not in sys.argv:fit()
    export(Path(__file__).with_name("ticketbot-lora.npz") if "--bundled" in sys.argv else D/"lora.npz")
