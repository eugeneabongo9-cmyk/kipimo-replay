// Ranking is label-free. Outcomes enter only after a queue is in order.
namespace Priority {
  type Mode = "drop" | "old" | "new";
  type Name = "search" | "reader";
  type Signal = {id:number;old:number;new:number;change:"same"|"answer"|"source"|"both"};
  type Row = Signal & {result:string};
  type Part = {
    rows:Row[]; band:[number,number][];
    summary:{changed:number;cases:number;losses:number;gains:number;correct:number[];
      decision:string;last_loss:Record<Mode,number>};
  };
  type Arm = {source:string;span:[number,number]};
  type Details = {docs:Record<string,string>;cases:{arms:Arm[];q:string;answers:string[]}[]};
  export type Study = {cohorts:Record<Name,Part>;queues_sha256:string; local?:Record<Name,Details>};
  const modes:Mode[]=["drop","old","new"];
  const names:Record<Name,string[]>={search:["BM25","E5"],reader:["OPUS","NLLB"]};
  const labels:Record<Mode,string>={drop:"Margin drop",old:"Original margin",new:"New margin"};
  const rules:Record<Mode,string>={
    drop:"Start where the gap between the top two answer scores shrank most.",
    old:"Start where the old reader preferred its top answer by the widest margin.",
    new:"Start where the new reader’s two best answers scored closest together."
  };
  const reasons:Record<string,string>={Y:"Exact answer",D:"Wrong passage",S:"Wrong span","?":"Reference absent"};
  const lost=(r:Row)=>r.result[0]==="Y"&&r.result[1]!=="Y";
  export function rank(signals:Signal[],mode:Mode){
    const key=(r:Signal)=>mode==="drop"?r.new-r.old:mode==="old"?-r.old:r.new;
    return signals.filter(r=>r.change!=="same").sort((a,b)=>key(a)-key(b)||a.id-b.id).map(r=>r.id);
  }
  function el<K extends keyof HTMLElementTagNameMap>(tag:K,s="",cls=""){
    const n=document.createElement(tag); n.textContent=s;n.className=cls;return n;
  }
  function svg(tag:string,attrs:Record<string,string|number>,s=""){
    const n=document.createElementNS("http://www.w3.org/2000/svg",tag);
    for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));
    if(s)n.textContent=s;
    return n;
  }
  function graph(area:HTMLElement,band:[number,number][],points:number[],budget:number,mode:Mode){
    const w=area.clientWidth,h=area.clientHeight;
    if(!w||!h)return;
    const n=points.length-1,total=points[n];
    const x=(i:number)=>26+(w-41)*i/n;
    const y=(v:number)=>18+(h-60)*(1-v/total);
    const chart=svg("svg",{viewBox:"0 0 "+w+" "+h,"aria-hidden":"true"});
    const label=(a:number,b:number,s:string,anchor="middle")=>svg("text",{x:a,y:b,"text-anchor":anchor,"font-size":12,fill:"#52696c"},s);
    const line=(a:number,b:number,c:number,d:number,stroke:string,dash="")=>svg("line",{x1:a,y1:b,x2:c,y2:d,stroke,"stroke-dasharray":dash||"none"});
    const ticks=total>8?[0,3,6,9,total]:[0,2,4,total];
    for(const v of ticks)chart.append(line(x(0),y(v),x(n),y(v),"#e1eae7"),label(x(0)-8,y(v)+4,String(v),"end"));
    for(const i of [0,Math.round(n/4),Math.round(n/2),Math.round(n*3/4),n]){
      chart.append(label(x(i),h-24,String(i)));
    }
    chart.append(label((w+12)/2,h-5,"Changes reviewed"));
    const top=band.map((v,i)=>x(i)+","+y(v[1])),bottom=band.map((v,i)=>x(i)+","+y(v[0]));
    chart.append(svg("polygon",{points:[...top,...bottom.reverse()].join(" "),fill:"#dce8ea",opacity:.9}));
    chart.append(line(x(0),y(0),x(n),y(total),"#617d84","5 4"));
    // Exact staircase. Each vertical move is one observed lost answer.
    let path="M"+x(0)+" "+y(0);
    for(let i=1;i<=n;i++)if(points[i]!==points[i-1])path+=" H"+x(i)+" V"+y(points[i]);
    chart.append(svg("path",{d:path+" H"+x(n),stroke:"#007356","stroke-width":2.6,fill:"none","stroke-linejoin":"round"}));
    chart.append(line(x(budget),y(0),x(budget),y(total),"#1e4e4e","3 3"));
    chart.append(svg("circle",{cx:x(budget),cy:y(points[budget]),r:5.5,fill:"#007356",stroke:"#fff","stroke-width":2}));
    area.replaceChildren(chart);
    area.setAttribute("aria-label",labels[mode]+". Reviewing "+budget+" of "+n+" changes finds "+points[budget]+" of "+total+" losses.");
  }

  export function mount(study:Study,archiveIds:number[]){
    const get=(id:string)=>document.getElementById("pq-"+id)!;
    const put=(id:string,s:string|number)=>{get(id).textContent=String(s)};
    const press=(button:HTMLElement,b:boolean)=>button.setAttribute("aria-pressed",String(b));
    const slider=get("count") as HTMLInputElement,pick=get("case") as HTMLSelectElement;
    const budget=()=>Number(slider.value);
    const preset=(pct:number)=>Math.ceil(pct*Number(slider.max)/100);
    let name:Name="search",mode:Mode="drop";
    let part:Part,queues:Record<Mode,Row[]>,curves:Record<Mode,number[]>;
    const caseId=(r:Row)=>name==="reader"?archiveIds[r.id]:r.id;
    const info=()=>part.summary;
    const selected=()=>queues[mode][pick.selectedIndex];
    const inside=(index:number)=>index<budget();
    const sum=(k:Mode)=>curves[k][budget()];
    function draw(){graph(get("graph"),part.band,curves[mode],budget(),mode)}
    function local(r:Row){
      const root=get("local");root.replaceChildren();
      if(!study.local)return;
      const d=study.local[name],item=d.cases[r.id],q=el("h3",item.q);
      q.lang=name==="reader"?"sw":"en";
      root.append(q,el("p","Reference · "+item.answers.join(" / ")));
      item.arms.forEach((arm,j)=>{
        const [lo,hi]=arm.span,text=Array.from(d.docs[arm.source]);
        const box=el("blockquote");
        box.append(el("b",names[name][j]+" · "),text.slice(0,lo).join(""),el("mark",text.slice(lo,hi).join("")),text.slice(hi).join(""));
        root.append(box);
      });
    }
    function annotate(){
      const idx=pick.selectedIndex,r=selected();
      for(const button of get("loss-list").querySelectorAll("button")){
        const pos=Number(button.dataset.pos);
        const state=inside(pos);
        button.classList.toggle("in",state);
        press(button,pos===idx);
        button.textContent=(state?"✓ ":"× ")+(pos+1);
        button.title="Case "+caseId(queues[mode][pos])+" · "+(state?"In queue":"Outside budget");
        button.setAttribute("aria-label","Position "+(pos+1)+", "+button.title);
      }
      const status=get("status");
      const desc=lost(r)?"Lost":r.result[1]==="Y"?"Gained":"Both missed";
      status.textContent=desc+" · "+(inside(idx)?"In queue":"Outside budget");
      status.className="badge "+(lost(r)?"bad":r.result[1]==="Y"?"good":"");
    }
    const positionButtons=modes.map(k=>{
      const btn=el("button",labels[k]);
      btn.append(el("b"));
      btn.addEventListener("click",()=>changeOrder(k));
      return btn;
    });
    get("ranking").append(el("span","Case position by order"),...positionButtons);
    function show(){
      annotate();
      const idx=pick.selectedIndex,r=selected(),panel=get("comparison");
      (get("prev") as HTMLButtonElement).disabled=idx===0;
      (get("next") as HTMLButtonElement).disabled=idx===queues[mode].length-1;
      panel.replaceChildren();
      positionButtons.forEach((btn,j)=>{
        const k=modes[j],pos=queues[k].indexOf(r)+1;
        press(btn,k===mode);
        btn.querySelector("b")!.textContent="#"+pos;
      });
      for(const [j,arm] of names[name].entries()){
        const card=el("div","","pq-response"),margin=el("em","Margin");
        margin.append(el("strong",((j?r.new:r.old)/1e6).toFixed(3)));
        card.append(el("span",arm),el("b",reasons[r.result[j]],r.result[j]==="Y"?"good":""),margin);
        panel.append(card);
      }
      const why=r.change==="source"?"The passage changed even though the answer text stayed the same.":
        name==="search"?"Both the cited passage and the answer changed.":"The reader chose a different span from the same passage.";
      put("explain",why+" Queue ID "+r.id+".");
      get("open-reader").hidden=name!=="reader";
      local(r);
    }
    function adjust(){
      const b=budget(),s=info(),found=sum(mode),missed=s.losses-found,range=part.band[b];
      put("used",b); put("total","of "+s.changed+" changes");
      slider.setAttribute("aria-valuetext",b+" of "+s.changed+" changes");
      for(const btn of get("budgets").querySelectorAll("button"))press(btn,preset(Number(btn.dataset.share))===b);
      for(const k of modes){
        const btn=get(k);press(btn,k===mode);
        btn.querySelector("b")!.textContent=sum(k)+" / "+s.losses;
      }
      put("rule",rules[mode]);put("line",labels[mode]);
      put("description","With "+b+" reviews, this order finds "+found+" of "+s.losses+" losses. Random review averages "+(b*s.losses/s.changed).toFixed(2)+" at this budget, with a 95% range of "+range[0]+" to "+range[1]+".");
      put("outcome",(missed?missed+" of "+s.losses+" losses "+(missed===1?"falls":"fall")+" outside the queue.":"Every known loss is in this queue.")+" Select a position to inspect it. ✓ Included · × Outside budget.");
      (get("export") as HTMLButtonElement).disabled=b===0;
      draw();annotate();
    }
    function changeOrder(k:Mode,keep=true){
      const id=keep?selected()?.id:undefined;
      mode=k;
      const q=queues[k],list=get("loss-list");
      list.replaceChildren();
      pick.replaceChildren(...q.map((r,i)=>new Option("#"+(i+1)+" · Case "+caseId(r),String(r.id))));
      for(const [pos,r] of q.entries())if(lost(r)){
        const btn=el("button");btn.dataset.pos=String(pos);
        btn.addEventListener("click",()=>{pick.selectedIndex=pos;show()});
        list.append(btn);
      }
      pick.selectedIndex=id===undefined?q.findIndex(lost):q.findIndex(r=>r.id===id);
      show();adjust();
    }
    function choose(k:Name){
      name=k;part=study.cohorts[k];
      const s=info(), [before,after]=names[k];
      queues={} as Record<Mode,Row[]>;curves={} as Record<Mode,number[]>;
      const signals=part.rows.map(({id,old,new:next,change})=>({id,old,new:next,change}));
      for(const m of modes){
        const q=rank(signals,m).map(i=>part.rows[i]);
        queues[m]=q;
        const values=[0];
        for(const r of q)values.push(values[values.length-1]+Number(lost(r)));
        curves[m]=values;
      }
      slider.max=String(s.changed);slider.value=String(preset(10));
      press(get("search"),k==="search");press(get("reader"),k==="reader");
      put("source",k==="search"?"TyDi QA   /   1,000 English questions   /   Search change":"AfriQA   /   295 Kiswahili questions   /   Reader change");
      put("lead","Switching from "+before+" to "+after+" raised correct answers from "+s.correct[0]+" to "+s.correct[1]+". The new system gained "+s.gains+" answers and lost "+s.losses+" the old system got right.");
      put("context",k==="search"?"The search engine changed. The same reader extracted both answers.":"The translator changed. The reader used the same English passage.");
      put("decision",s.decision==="BLOCK"?"Update blocked":"On hold");
      put("limit",k==="search"?"This English study used 1,000 previously unused public training questions, one per screened article, and a fixed pool of their passages. The screen can miss paraphrases.":"This is a retrospective reader comparison. Thirty references were absent from their designated passages. Case numbers retain the original AfriQA IDs. Queue IDs follow file order.");
      changeOrder("drop",false);
    }
    get("reader").addEventListener("click",()=>choose("reader"));
    get("search").addEventListener("click",()=>choose("search"));
    get("reset").addEventListener("click",()=>choose(name));
    slider.addEventListener("input",adjust);
    get("graph").addEventListener("click",e=>{
      const rect=get("graph").getBoundingClientRect();
      slider.value=String(Math.round((e.clientX-rect.left-26)/(rect.width-41)*info().changed));adjust();
    });
    new ResizeObserver(draw).observe(get("graph"));
    for(const btn of get("budgets").querySelectorAll("button")){
      btn.addEventListener("click",()=>{slider.value=String(preset(Number(btn.dataset.share)));adjust()});
    }
    for(const k of modes)get(k).addEventListener("click",()=>changeOrder(k));
    pick.addEventListener("change",show);
    for(const [id,step] of [["prev",-1],["next",1]] as const)get(id).addEventListener("click",()=>{pick.selectedIndex+=step;show()});
    get("open-reader").addEventListener("click",()=>{
      const id=String(caseId(selected()));
      document.getElementById("reader-tab")!.click();
      document.getElementById("rd-reset")!.click();
      document.querySelector<HTMLButtonElement>('#rd-filters [data-kind="all"]')!.click();
      const select=document.getElementById("rd-id") as HTMLSelectElement;
      select.value=id;select.dispatchEvent(new Event("change"));select.focus();select.scrollIntoView({block:"center"});
    });
    get("export").addEventListener("click",()=>{
      const data={schema:"kipimo.queue.v1",queues_sha256:study.queues_sha256,cohort:name,mode,budget:budget(),ids:queues[mode].slice(0,budget()).map(r=>r.id)};
      const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
      const link=el("a");link.href=url;link.download="queue-"+name+"-"+mode+"-"+budget()+".json";link.click();
      setTimeout(()=>URL.revokeObjectURL(url),2000);
    });
    choose("search");
  }
}
