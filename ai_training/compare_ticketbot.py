"""Same teacher-forced context and greedy generation for each local model."""
import json,urllib.request,re,sys,hashlib,collections
from ticketfit import D,examples
def prompt(msgs):
    return "".join("<|start_header_id|>"+m["role"]+"<|end_header_id|>\n\n"+m["content"].strip()+"<|eot_id|>" for m in msgs)+"<|start_header_id|>assistant<|end_header_id|>\n\n"
def score(a,b):
    def words(s):return collections.Counter(re.findall(r"[a-z0-9]+",s.lower()))
    x,y=words(a),words(b)
    return 2*sum((x&y).values())/max(1,sum(x.values())+sum(y.values()))
def run(model):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    url="http://127.0.0.1:11434"
    tags=json.load(opener.open(url+"/api/tags",timeout=10))["models"]
    digest=next(t["digest"] for t in tags if t["name"]==model and not t.get("remote_host"))
    scores=[]
    for i,m in enumerate(examples("test")):
        for j in range(2,len(m),2):
            body=dict(model=model,raw=True,prompt=prompt(m[:j]),stream=False,keep_alive="10m",
                      options=dict(temperature=0,num_ctx=1024,num_predict=55,seed=7,num_thread=3,stop=["<|eot_id|>"]))
            key=hashlib.sha256((digest+json.dumps(body)).encode()).hexdigest()
            path=D/("answer-"+key+".json")
            if not path.exists():
                req=urllib.request.Request(url+"/api/generate",json.dumps(body).encode(),{"Content-Type":"application/json"})
                with opener.open(req,timeout=240) as res: response=json.load(res)
                assert response["done"] and response["response"].strip()
                path.write_text(json.dumps(dict(text=response["response"],reason=response.get("done_reason"))))
            a=json.loads(path.read_text())
            scores.append(dict(row=i,turn=j//2,f1=score(a["text"],m[j]["content"]),text=a["text"],reason=a["reason"]))
            print(model,i,j//2,round(scores[-1]["f1"],3),flush=True)
    result=dict(model=model,digest=digest,f1=sum(x["f1"] for x in scores)/len(scores),turns=scores)
    (D/(model.split(":")[0]+"-eval.json")).write_text(json.dumps(result,indent=2))
    print("mean word F1",result["f1"])
if __name__=="__main__":run(sys.argv[1])
