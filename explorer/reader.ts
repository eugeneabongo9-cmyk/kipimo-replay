// All four variants see the same retrieved source. UI filters only change the review queue.
namespace ReaderLab {
  type Cell = "00" | "10" | "01" | "11";
  type Base = Cell | "sw";
  type Outcome = "gain" | "loss" | "kept" | "miss";
  type Filter = Outcome | "prior" | "all";
  type Row = {id:number; group:number; label:string; original:string; cells:string; shape:string};
  type Proxy = {eligible:number; opus:number; nllb:number};
  interface Detail {
    sw:string; opus:string; nllb:string; ref:string; src:string;
    spans:([number,number] | null)[];
  }
  export interface Study {
    rows:Row[];
    events_sha256:string;
    summary:{
      dev:{anchors:Proxy;question_word:Proxy;chrf:{opus:number;nllb:number}};
      intervals:Partial<Record<Cell,{bounds:number[];delta:number}>>;
      effects:{translator:number;append:number;interaction:number;total:number};
      recovered:Record<Cell,number[]>;
    };
    local?:{docs:Record<string,string>;cases:Record<number,Detail>};
  }
  const cells:Cell[]=["00","10","01","11"];
  const names:Record<Base,string>={"00":"OPUS","10":"NLLB","01":"OPUS + Kiswahili","11":"NLLB + Kiswahili",sw:"Kiswahili only"};
  const kinds:Outcome[]=["gain","loss","kept","miss"];
  const labels:Record<Filter,string>={gain:"Gained",loss:"Lost",kept:"Kept",miss:"Both missed",prior:"Four earlier losses",all:"All"};
  const outcomes:Record<string,string>={Y:"Correct answer",D:"Wrong source","?":"Reference absent",S:"Wrong span",F:"Text format differs",L:"Longer span",P:"Partial answer",X:"Different text"};
  const status=(r:Row,key:Base)=>key==="sw"?r.original:r.cells[cells.indexOf(key)];
  const prior=(r:Row)=>r.original==="Y" && r.cells[0]!=="Y";
  const signed=(x:number)=>(x>0?"+":"")+x;
  const pp=(x:number)=>(x>0?"+":"")+(100*x).toFixed(1);
  function el<K extends keyof HTMLElementTagNameMap>(tag:K,copy="",cls=""){
    const n=document.createElement(tag); n.textContent=copy; n.className=cls; return n;
  }

  export function mount(study:Study){
    const get=(id:string)=>document.getElementById("rd-"+id)!;
    const put=(id:string,value:number|string)=>{get(id).textContent=String(value)};
    const base=get("base") as HTMLSelectElement;
    const pick=get("id") as HTMLSelectElement;
    let target:Cell="10", focus:Filter="loss", selected:Row[]=[];
    const from=()=>base.value as Base;
    const score=(key:Base)=>study.rows.filter(r=>status(r,key)==="Y").length;
    const kind=(r:Row):Outcome=>status(r,from())==="Y" ?
      (status(r,target)==="Y"?"kept":"loss"):(status(r,target)==="Y"?"gain":"miss");
    const subset=(key:Filter)=>study.rows.filter(r=>key==="all"||(key==="prior"?prior(r):kind(r)===key));
    function cohort(){
      const before=score(from()),after=score(target),gains=subset("gain").length,losses=subset("loss").length;
      return {before,after,gains,losses,delta:after-before,decision:losses?"BLOCK":"HOLD"};
    }
    function detail(r:Row){
      const area=get("private");
      area.replaceChildren();
      if(!study.local){
        area.append(el("p","This shared report omits source text. Run make reader-study with the pinned models for translations and highlighted passages.","help"));
        return;
      }
      const item=study.local.cases[r.id], source=study.local.docs[item.src], span=item.spans[cells.indexOf(target)];
      const question=el("p",item.sw,"q");question.lang="sw";
      area.append(question,el("p","OPUS · "+(item.opus||"Empty")),el("p","NLLB · "+(item.nllb||"Empty")),
        el("p","Reference · "+item.ref));
      const quote=el("blockquote");
      if(span){
        // Python records Unicode code points. String.slice would index UTF-16 code units.
        const chars=Array.from(source);
        quote.append(chars.slice(0,span[0]).join(""),el("mark",chars.slice(span[0],span[1]).join("")),chars.slice(span[1]).join(""));
      }else quote.textContent="No span returned.";
      area.append(quote);
    }
    function show(){
      const index=pick.selectedIndex,r=selected[index],area=get("case");
      area.replaceChildren(); get("private").replaceChildren();
      (get("prev") as HTMLButtonElement).disabled=index<=0;
      (get("next") as HTMLButtonElement).disabled=index<0||index===selected.length-1;
      if(!r){
        put("index","No matching questions");
        area.append(el("p","Choose another outcome or change the reader input.","note"));return;
      }
      put("index",(index+1)+" of "+selected.length+" · Family "+r.group);
      const cards=el("div","","rd-cards");
      for(const key of ["sw",...cells] as Base[]){
        const code=key==="sw"?r.original:r.shape[cells.indexOf(key)],box=el("div","",(code==="Y"?"hit ":"")+(key===target?"chosen":""));
        box.append(el("span",names[key]),el("b",outcomes[code]));
        cards.append(box);
      }
      const fixes=cells.filter(c=>status(r,c)==="Y").map(c=>names[c]);
      let why=kind(r)==="loss"?"The same passage supported a correct answer before the change. The selected input lost it.":
        kind(r)==="gain"?"The reader recovered the exact answer from the same passage.":
        kind(r)==="kept"?"Both reader inputs returned the exact answer.":"Neither reader input returned the exact answer.";
      if(r.original==="D")why="Search missed the designated passage. A reader change alone cannot fix this source error.";
      if(r.label==="absent")why=r.original==="D"?why+" The reference is also missing from that passage.":"The designated passage does not contain the supplied reference. The exact score cannot assess this answer fairly.";
      if(prior(r))why="The original Kiswahili reader answered correctly. OPUS lost this answer. "+
        (fixes.length?"Recovered by "+fixes.join(" and ")+".":"None of the four translated inputs recovered it.");
      const form=r.shape[cells.indexOf(target)];
      if(form==="L")why+=" The predicted span contains the reference plus extra words or numbers. It still fails exact scoring.";
      if(form==="P")why+=" The prediction contains only part of the reference.";
      if(form==="F")why+=" The words match after normalization. The original text differs.";
      area.append(cards,el("p",why));
      detail(r);
    }
    function queue(filter:Filter,keep=false){
      const current=pick.value;
      focus=filter;
      selected=subset(focus);
      for(const button of get("filters").querySelectorAll("button")){
        const k=button.dataset.kind as Filter;
        button.textContent=labels[k]+(k==="prior"?"":" · "+subset(k).length);
        button.setAttribute("aria-pressed",String(k===focus));
      }
      pick.replaceChildren(...selected.map(r=>new Option("Case "+r.id,String(r.id))));
      pick.disabled=selected.length===0;
      if(keep&&selected.some(r=>String(r.id)===current))pick.value=current;
      show();
    }
    function refresh(){
      const c=cohort(),start=from();
      for(const key of cells){
        const b=get("path-"+key);b.setAttribute("aria-pressed",String(key===target));
        b.querySelector("em")!.style.left=100*c.before/study.rows.length+"%";
      }
      put("pair",names[start]+" → "+names[target]);
      put("decision",start===target?"Control":c.decision);
      get("decision").classList.toggle("neutral",!c.losses);
      put("before",c.before);put("after",c.after);put("net",signed(c.delta)+" net");
      const map=get("units"),legend=get("key");
      map.replaceChildren();legend.replaceChildren();
      for(const key of kinds){
        const items=subset(key);
        map.append(...items.map(()=>el("i","","rd-"+key)));
        const button=el("button",labels[key]+" "+items.length,"rd-"+key);
        button.addEventListener("click",()=>{
          queue(key);
          const active=get("filters").querySelector<HTMLButtonElement>('[aria-pressed="true"]')!;
          active.focus();
        });
        legend.append(button);
      }
      const recovered=study.summary.recovered[target].length;
      const lost=subset("loss").map(r=>r.shape[cells.indexOf(target)]);
      const reasons=[["L","longer"],["P","partial"],["F","format"],["X","different text"]].map(([key,label])=>{
        const n=lost.filter(s=>s===key).length;
        return n?n+" "+label:"";
      }).filter(Boolean);
      put("triage",reasons.length?"Lost spans · "+reasons.join("  /  "):"No exact answers lost in this comparison");
      put("story",(start===target?"The inputs match.":c.losses?"A single loss blocks replacement.":"No losses here. Live approval still needs fresh evidence.")+
        " "+names[target]+" recovered "+recovered+" of the four earlier losses.");
      const uncertainty=study.summary.intervals[target];
      put("bounds",start==="00"&&uncertainty?
        "Family average "+pp(uncertainty.delta)+" percentage points. Adjusted interval "+uncertainty.bounds.map(pp).join(" to ")+". One square per question.":
        "One square per question. The 295 cases were reviewed previously and cannot confirm a release.");
      queue(focus,true);
    }
    for(const key of cells){
      const button=el("button",names[key]),track=el("span","","rd-track"),fill=el("i");
      button.id="rd-path-"+key;
      fill.style.width=100*score(key)/study.rows.length+"%";
      track.append(fill,el("em"));track.setAttribute("aria-hidden","true");
      button.append(track,el("b",String(score(key))));
      button.addEventListener("click",()=>{target=key;refresh()});
      get("paths").append(button);
    }
    for(const key of ["loss","gain","kept","miss","all","prior"] as Filter[]){
      const button=el("button");button.dataset.kind=key;
      button.addEventListener("click",()=>queue(key));
      get("filters").append(button);
    }
    const dev=study.summary.dev;
    function metric(title:string,values:{opus:number;nllb:number},denom?:number){
      const block=el("div");block.append(el("h3",title));
      for(const key of ["opus","nllb"] as const){
        const row=el("div","","rd-metric"),track=el("span"),bar=el("i");
        bar.style.width=100*values[key]/(denom??100)+"%";
        track.append(bar);
        row.append(el("div",key.toUpperCase()),track,el("b",denom?values[key]+" / "+denom:values[key].toFixed(2)));
        block.append(row);
      }
      get("metrics").append(block);
    }
    metric("Translation overlap · chrF++",dev.chrf);
    metric("Capitalized words and digits kept",dev.anchors,dev.anchors.eligible);
    metric("Question word matched",dev.question_word,dev.question_word.eligible);
    const e=study.summary.effects;
    put("method","In the separate answer replay, switching the translator changed the total by "+signed(e.translator)+
      ". Adding Kiswahili to OPUS changed it by "+signed(e.append)+". The interaction was "+signed(e.interaction)+
      ", giving a combined change of "+signed(e.total)+". Intervals compare each variant with OPUS across 277 families using 10,000 paired resamples and a correction for three comparisons. All 30 missing references stay in the denominator.");
    base.addEventListener("change",refresh);
    pick.addEventListener("change",show);
    for(const [id,step] of [["prev",-1],["next",1]] as const){
      get(id).addEventListener("click",()=>{pick.selectedIndex+=step;show()});
    }
    get("reset").addEventListener("click",()=>{base.value="00";target="10";focus="loss";pick.value="";refresh()});
    get("export").addEventListener("click",()=>{
      const packet={schema:"kipimo.reader.v1",events_sha256:study.events_sha256,base:from(),target,filter:focus,
        production:"HOLD",cohort:cohort(),cases:selected};
      const url=URL.createObjectURL(new Blob([JSON.stringify(packet,null,2)],{type:"application/json"}));
      const link=el("a");link.href=url;link.download="reader-"+from()+"-"+target+"-"+focus+".json";link.click();
      setTimeout(()=>URL.revokeObjectURL(url),2000);
    });
    refresh();
  }
}
