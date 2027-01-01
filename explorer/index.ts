// Render untrusted trace text only through DOM text nodes.
(() => {
  if(typeof document==="undefined")return;
  type Term = "candidate" | "repair";
  interface Trace { id:string; lang:string; cell:string; hits:string[]; answer:string|null; citation:string|null }
  interface Data {
    questions:[string,string,string][];
    gold:Record<string,[string|null,string|null]>;
    docs:Record<string,string>;
    candidate:{events:Trace[]};
    repair:{events:Trace[]};
  }
  interface Slice {
    questions:number; articles:number; gains:number; losses:number; bounds:number[];
    delta:number; correct:Record<string,number>;
  }
  interface Field {
    summary:{qa:Record<string,Slice>; transit:Record<string,{decision:string;critical:number;ok:number}>};
    counts:Record<string,Record<string,Record<string,{ok?:number;critical?:number;miss?:number}>>>;
    wrong:Record<string,number>; routes:number; stops:number;
    hits:Record<string,Record<string,number>>;
    rounds:{n:number;p95_ms:number;p99_ms:number;requests_per_second:number}[];
  }
  interface Bench {
    priority:Priority.Study;
    readerStudy:ReaderLab.Study;
    translation:Translation.Study;
    lab:Playground.Lab;
    confidence:Confidence.Study;
    field:Field;
    study:{verdict:string; total:number; counts:Record<string,Record<string,number>>; intervals:{families:number}};
    public:{lang:string; n:number; docs:number; hits:number; ndcg:number; recall:number; native:number; python:number}[];
    ranks:Record<string,Record<string,{top1:number;ndcg10:number}>>;
    reader:Record<string,{en:number;sw:number;invalid:number}>;
  }
  const get=(id:string)=>document.getElementById(id)!;
  const pick=get("pick") as HTMLSelectElement;
  const language=get("language") as HTMLSelectElement;
  const node=(tag:string, text="", cls="")=>{
    const n=document.createElement(tag); n.className=cls; n.textContent=text; return n;
  };
  const data:Data=JSON.parse(get("payload").textContent!);
  const bench:Bench=JSON.parse(get("benchdata").textContent!);
  const options=Array.from(pick.options);
  const mode=():Term=>get("repair").getAttribute("aria-pressed")==="true"?"repair":"candidate";
  const trace=()=>data[mode()].events.filter(e=>e.id===pick.value);
  const state=get("trace-grid");
  const cellTitle:Record<string,string>={"00":"Baseline","10":"Search only","01":"Reader only","11":"Both changes"};
  function render(){
    const rows=trace();
    state.replaceChildren();
    const valid=rows.length===4 && new Set(rows.map(e=>e.cell)).size===4 && rows.every(e=>
      Object.hasOwnProperty.call(cellTitle,e.cell)&&e.hits.length===2&&e.hits.every(h=>typeof data.docs[h]==="string")
      &&(e.answer===null?e.citation===null:e.citation===e.hits[0]&&data.docs[e.hits[0]].includes(e.answer)));
    (get("export") as HTMLButtonElement).disabled=!valid;
    if(!valid){state.append(node("p","This case is incomplete. Export disabled.","bad"));return}
    for(const cell of ["00","10","01","11"]){
      const row=rows.find(r=>r.cell===cell)!;
      const [value,source]=data.gold[row.id];
      const correct=value===row.answer&&source===row.citation;
      const item=node("article","","combo");
      item.append(node("div",cell+"  ·  "+cellTitle[cell],"caption"));
      item.append(node("h3",(row.answer??"Abstain")+" · "+(correct?"Correct":"Incorrect"),correct?"good":"bad"));
      const excerpt=node("p"); excerpt.lang=row.lang;
      const top=data.docs[row.hits[0]];
      const offset=row.answer?top.indexOf(row.answer):-1;
      if(row.answer&&offset>=0)excerpt.append(top.slice(0,offset),node("mark",row.answer),top.slice(offset+row.answer.length));
      else excerpt.textContent=top;
      item.append(excerpt);
      const detail=node("details");
      detail.append(node("summary",row.hits.join(" → ")+" · Ranked passages"));
      for(const hit of row.hits) detail.append(node("p",hit+" · "+data.docs[hit]));
      item.append(detail);state.append(item);
    }
  }
  language.addEventListener("change",()=>{
    const matches=options.filter(o=>!language.value||o.value.startsWith(language.value+"-"));
    const previous=pick.value;
    pick.replaceChildren(...matches);
    if(matches.some(o=>o.value===previous))pick.value=previous;
    if(matches.length)pick.dispatchEvent(new Event("change"));
    else render();
  });
  for(const id of ["candidate","repair"])get(id).addEventListener("click",render);
  pick.addEventListener("change",render);
  get("export").addEventListener("click",()=>{
    const id=pick.value;
    const rows=trace();
    const passages=Object.fromEntries(rows.flatMap(row=>row.hits.map(k=>[k,data.docs[k]])));
    const doc={schema:"kipimo.case.v1",variant:mode(),question:data.questions.find(q=>q[0]===id),gold:data.gold[id],passages,events:rows};
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([JSON.stringify(doc,null,2)],{type:"application/json"}));
    a.download="kipimo-"+id+"-"+mode()+".json";a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  });
  const pct=(n:number)=>(n*100).toFixed(1)+"%";
  function table(headers:string[], rows:string[][]){
    const t=node("table");
    const head=node("tr");
    for(const h of headers)head.append(node("th",h));t.append(head);
    for(const cells of rows){const tr=node("tr"); for(const text of cells)tr.append(node("td",text));t.append(tr)}
    return t;
  }
  const counts=bench.study.counts;
  const totals=(key:string)=>counts.en[key]+counts.sw[key];
  get("study-score").textContent=totals("11")+" / "+bench.study.total;
  get("study-hold").textContent=bench.study.verdict;
  get("study-text").textContent="The combined ranker and reader got "+totals("11")+" cases right. Direct route lookup got "+totals("metadata")+". The evaluation has "+bench.study.intervals.families+" synthetic families, below the predeclared minimum of 200.";
  get("qa-results").append(table(["System","English","Kiswahili"],[["00","Baseline"],["10","Rerank only"],["01","Reader only"],["11","Combined"],["agent","Two-tool agent"],["metadata","Route lookup"]].map(([key,name])=>[name,counts.en[key]+"/320",counts.sw[key]+"/320"])));
  get("rank-results").append(table(["First source correct","English","Kiswahili"],[["bm25","BM25"],["dense","Multilingual E5"],["rrf","Rank fusion"],["reranked","Learned reranker"]].map(([k,name])=>[name,pct(bench.ranks.en[k].top1),pct(bench.ranks.sw[k].top1)])));
  for(const p of bench.public){
    const panel=node("article","","panel");
    panel.append(node("div","MIRACL  /  "+p.lang,"eyebrow"),node("h2",p.docs.toLocaleString("en-US")+" passages"));
    panel.append(node("p",p.hits+" of "+p.n+" questions had a known relevant passage in the index.","description"));
    panel.append(table(["nDCG@10","Recall@20"],[[p.ndcg.toFixed(4),pct(p.recall)]]));
    panel.append(node("p","Search p95 · Python "+p.python.toFixed(1)+" ms · C++ "+p.native.toFixed(1)+" ms","note"));
    get("ir-results").append(panel);
  }
  get("generated").append(table(["FLAN-T5 prompt","Correct","Invalid format or support"],[["00","Minimal"],["01","Constrained"]].map(([k,n])=>[n,(bench.reader[k].en+bench.reader[k].sw)+"/16",bench.reader[k].invalid+"/16"])));
  const field=bench.field;
  const models = [["ranker","Reranker"],["agent","Two-tool agent"],["guard","Guarded lookup"]];
  const conditions:Record<string,string> = {
    clean:"The question and the metadata name the same trip. Quote the departure and cite its source.",
    missing:"Only the question gives a trip ID. An exact match can still identify the correct departure.",
    swapped:"The metadata points to a different trip on the same route at the same stop. The correct action is to abstain.",
    stale:"The snapshot date precedes the service day. Refuse the request even if the time looks plausible."
  };
  get("field-verdict").textContent=field.summary.transit.ranker.decision;
  get("field-lede").textContent="The frozen ranker cited the wrong trip in "+field.wrong.ranker.toLocaleString("en-US")+
    " conflict tests. The challenge uses scheduled departures across "+field.routes+" MBTA routes and "+field.stops+" origin stops.";
  const trialLang=get("trial-lang") as HTMLSelectElement;
  const trialMode=get("trial-mode") as HTMLSelectElement;
  function renderTrial(){
    const selected=field.counts[trialLang.value][trialMode.value];
    get("scenario").textContent=conditions[trialMode.value];
    const rows=models.map(([key,label])=>{
      const group=selected[key];
      return [label,String(group.ok??0),String(group.critical??0),String(group.miss??0)];
    });
    get("trial-table").replaceChildren(table(["System","Correct","Critical","Other miss"],rows));
    get("trial-note").textContent="A critical error is an unsafe quote. The guarded lookup had "+
      field.summary.transit.guard.critical+" critical errors across all four conditions. Its live decision remains "+
      field.summary.transit.guard.decision+" pending independent rider-language evaluation.";
  }
  trialLang.addEventListener("change",renderTrial);
  trialMode.addEventListener("change",renderTrial);
  renderTrial();
  const qa=field.summary.qa;
  get("field-scores").append(table(["Search + reader","English","Kiswahili"],[
    ["00","BM25 + FLAN-T5"],["10","E5 + FLAN-T5"],["01","BM25 + XLM-R"],["11","E5 + XLM-R"]
  ].map(([cell,label])=>[cell+" · "+label,...["en","sw"].map(lang=>qa[lang].correct[cell]+"/"+qa[lang].questions)])));
  get("hit-note").textContent="E5 retrieved the right source first for "+field.hits.en["1"]+
    " English and "+field.hits.sw["1"]+" Kiswahili questions. A retrieval hit still needs an exact answer.";
  for(const [lang,label] of [["en","English"],["sw","Kiswahili"]]){
    const s=qa[lang];
    const group=node("div","","outcome");
    const row=node("div","","row");
    row.append(node("h3",label),node("span",s.gains+" gains · "+s.losses+" losses","caption"));
    const track=node("div","","risk-track");
    track.setAttribute("aria-hidden","true");
    for(const [cls,count] of [["risk-win",s.gains],["risk-loss",s.losses]] as const){
      const bar=node("div","",cls); bar.style.width=pct(count/s.questions); track.append(bar);
    }
    group.append(row,track,node("p",s.articles+" articles · "+(s.delta*100).toFixed(1)+" point gain · bounds "+
      s.bounds.map(n=>(100*n).toFixed(1)).join(" to "),"description"));
    get("field-deltas").append(group);
  }
  get("field-load").append(table(["Round","Requests","p95 (ms)","p99 (ms)","Req/s"],
    field.rounds.map((r,i)=>[String(i+1),String(r.n),r.p95_ms.toFixed(3),r.p99_ms.toFixed(3),
      Math.round(r.requests_per_second).toLocaleString("en-US")])));
  Playground.mount(bench.lab);
  Confidence.mount(bench.confidence);
  Translation.mount(bench.translation);
  ReaderLab.mount(bench.readerStudy);
  Priority.mount(bench.priority,bench.readerStudy.rows.map(r=>r.id));
  Planner.mount(bench.priority);
  const tabs=["planner","priority","reader","translation","confidence-lab","lab","replay","results","field"];
  for(const id of tabs){
    get(id+"-tab").addEventListener("click",()=>{
      for(const part of tabs){
        get(part).hidden=part!==id;
        get(part+"-tab").setAttribute("aria-pressed",String(part===id));
      }
    });
  }
  render();
})();
