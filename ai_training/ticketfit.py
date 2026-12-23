from pathlib import Path
import csv,json,re,sys,hashlib,os
D=Path(__file__).resolve().parent/"ticketfit"
D.mkdir(exist_ok=True)
MODEL=next((Path.home()/".ollama/models/blobs").glob("sha256-dde5aa3fc5ff*"))
def prepare():
    seen=set()
    for split in ("test","train"):
        f=Path.home()/"Downloads"/f"TicketBot_{split}_English.csv"
        rows=[]
        for i,r in enumerate(csv.DictReader(f.open(encoding="utf-8-sig")),2):
            m=json.loads(r["messages"])
            expected=[dict(role=k.split("_")[0],content=r[k]) for k in ("system","user_1","assistant_1","user_2","assistant_2") if r[k]]
            if m!=expected or len(m) not in (3,5) or r["language"]!="English" or not all(x["content"].strip() for x in m):
                raise ValueError((split,i,"schema"))
            if re.search(r"[\w.+-]+@[\w.-]+|(?:password|token|api.key)\s*[:=]\s*\S+|\d{9,}",str(m),re.I):
                print("filtered",split,i);continue
            key=re.sub(r"\W","",m[1]["content"].casefold())
            if key in seen: print("duplicate",split,i);continue
            seen.add(key)
            rows.append(dict(messages=m))
        print(split,len(rows),sum(len(x["messages"])==5 for x in rows),flush=True)
        (D/f"{split}.jsonl").write_text("".join(json.dumps(x)+"\n" for x in rows),encoding="utf8")
def examples(split):
    for line in (D/f"{split}.jsonl").read_text().splitlines():
        yield json.loads(line)["messages"]
def encode(llm,m):
    tokens=[llm.token_bos()]
    targets=[]
    for x in m:
        header='<|start_header_id|>'+x['role']+'<|end_header_id|>\n\n'
        tokens+=llm.tokenize(header.encode(),add_bos=False,special=True)
        body=llm.tokenize(x["content"].strip().encode(),add_bos=False)+[128009]
        if x["role"]=="assistant":
            targets.extend(range(len(tokens)-1,len(tokens)+len(body)-1))
        tokens+=body
    return tokens,targets
def features():
    import llama_cpp as l,numpy as np
    llm=l.Llama(model_path=str(MODEL),n_ctx=512,n_batch=512,n_ubatch=512,n_threads=4,n_threads_batch=4,embedding=True,pooling_type=l.LLAMA_POOLING_TYPE_NONE,verbose=False)
    for split in ("train","test"):
        for i,m in enumerate(examples(split)):
            tokens,ix=encode(llm,m)
            path=cache(tokens)
            if path.exists(): continue
            assert len(tokens)<512
            llm.reset()
            llm._ctx.kv_cache_clear()
            llm._batch.set_batch(batch=tokens,n_past=0,logits_all=True)
            llm._ctx.decode(llm._batch)
            x=np.ctypeslib.as_array(l.llama_get_embeddings(llm._ctx.ctx),shape=(len(tokens),3072))[ix].copy()
            y=np.array(tokens)[np.array(ix)+1]
            assert np.isfinite(x).all() and x.std()>0
            np.savez(path,x=x,y=y)
            if i%10==0:print(split,i,x.shape,x.std(),flush=True)
def cache(tokens):
    return D/(hashlib.sha256(str(tokens).encode()).hexdigest()+".npz")
if __name__=="__main__":
    prepare()
    features()
