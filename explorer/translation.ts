// Only numeric IDs, aggregate evidence and categorical outcomes enter the shared report.
namespace Translation {
  type Engine = "e5" | "bm25";
  type Arm = "mt" | "human";
  type Scope = "all" | "extractable";
  type Cell = "00" | "10" | "01" | "11";
  type Filter = "loss" | "gain" | "kept" | "miss" | "all";
  type Row = Record<Engine,string> & {id:number; group:number; label:"exact"|"absent"|"moved"};
  type Counts = {correct:number; gains:number; losses:number; source_hits:number};
  interface Group {
    n:number;
    cells:Record<Cell,Counts>;
    effects:{search:number;reader:number;interaction:number;total:number};
  }
  interface Detail {
    forms:string[]; source:string; reference:string;
    ranked:Record<Engine,(string|null)[]>;
    spans:[number,string,number,number][];
  }
  export interface Study {
    rows:Row[];
    events_sha256:string;
    overlap:{question_lang:number};
    summary:Record<Scope,Record<Engine,Record<Arm,Group>>> & {
      families:number;
      intervals:Record<string,{delta:number;bounds:number[];direction:string}>;
    };
    local?:{cases:Record<number,Detail>;docs:Record<string,string>};
  }
  const cells:Cell[]=["00","10","01","11"];
  const names:Record<Cell,string>={"00":"Kiswahili only","10":"Search only","01":"Reader only","11":"Both stages"};
  const outcomes:Record<string,string>={Y:"Correct answer",S:"Wrong span",D:"Wrong source",N:"No passage","?":"Reference absent"};
  const filters:Filter[]=["loss","gain","kept","miss","all"];
  const captions:Record<Filter,string>={loss:"Lost",gain:"Gained",kept:"Kept correct",miss:"Both missed",all:"All"};
  const signed=(n:number)=>(n>0?"+":"")+n;
  const points=(n:number)=>(n*100).toFixed(1);
  function node(tag:string,text="",cls=""){
    const el=document.createElement(tag);
    el.textContent=text;el.className=cls;
    return el;
  }
  function subset(row:Row,engine:Engine,arm:Arm){
    const word=row[engine];
    return arm==="mt"?word.slice(0,4):word[0]+word.slice(4);
  }

  export function mount(study:Study){
    const get=(id:string)=>document.getElementById("tr-"+id)!;
    const put=(id:string,value:string|number)=>{get(id).textContent=String(value)};
    const arm=get("arm") as HTMLSelectElement;
    const scope=get("scope") as HTMLSelectElement;
    const pick=get("id") as HTMLSelectElement;
    let engine:Engine="e5", cell:Cell="01", filter:Filter="loss";
    let selected:Row[]=[];
    const path=()=>arm.value as Arm;
    const group=()=>study.summary[scope.value as Scope][engine][path()];
    const word=(row:Row)=>subset(row,engine,path());
    const category=(row:Row):Filter=>{
      const v=word(row);
      const right=v[cells.indexOf(cell)]==="Y";
      return v[0]==="Y"?(right?"kept":"loss"):(right?"gain":"miss");
    };
    const outcomesInView=()=>study.rows.filter(r=>scope.value==="all"||r.label!=="absent");
    const engineName=()=>engine==="e5"?"E5":"BM25";
    const verdict=()=>cell==="00"?"Control":path()==="human"?"Reference":group().cells[cell].losses?"Block":"Hold";
    const report=(r:Row)=>({
      id:r.id, family:r.group, reference:r.label, change:category(r),
      results:Object.fromEntries(cells.map((key,i)=>[key,outcomes[word(r)[i]]]))
    });

    // These inputs exist exclusively in the opt-in local report. JS strings are UTF-16,
    // so slice Unicode code points to use the same offsets as Python and SQLite.
    function showPrivate(r:Row){
      if(!study.local)return;
      const panel=get("private"), entry=study.local.cases[r.id];
      const english=path()==="mt"?1:2;
      const j=cell[1]==="1"?english:0;
      const src=entry.ranked[engine][cell[0]==="1"?english:0];
      const q=node("p",entry.forms[0],"q");
      q.lang="sw";
      panel.append(q,node("p",(english===1?"Machine":"Human")+" wording · "+(entry.forms[english]||"Empty")),
        node("p","English reference · "+entry.reference));
      if(!src)return;
      const span=entry.spans.find(([reader,key])=>reader===j&&key===src);
      const text=Array.from(study.local.docs[src]);
      const quote=node("blockquote");
      if(span){
        const [,,a,b]=span;
        quote.append(text.slice(0,a).join(""),node("mark",text.slice(a,b).join("")),text.slice(b).join(""));
      }else quote.textContent=text.join("");
      panel.append(node("p",names[cell]+" · "+src.slice(0,12)+(src===entry.source?" · designated passage":" · different passage"),"mono"),quote);
    }

    function showCase(){
      const parent=get("details");
      parent.replaceChildren();
      get("private").replaceChildren();
      const idx=pick.selectedIndex;
      const r=selected[idx];
      pick.disabled=!r;
      (get("prev") as HTMLButtonElement).disabled=idx<=0;
      (get("next") as HTMLButtonElement).disabled=!r||idx===selected.length-1;
      put("info",r?(idx+1)+" of "+selected.length+" · Family "+r.group:"No matching cases");
      if(!r){
        parent.append(node("p","This selection has no cases. Choose another filter.","note"));
        return;
      }
      const v=word(r), grid=node("div","","tr-cards");
      cells.forEach((c,i)=>{
        const card=node("div","",(c===cell?"is-active ":"")+(v[i]==="Y"?"pass":""));
        card.append(node("span",c+" · "+names[c],"caption"),node("b",outcomes[v[i]],v[i]==="Y"?"good":""));
        grid.append(card);
      });
      const why=r.label==="absent"?"The reference text is missing from the designated passage. This row cannot demonstrate reader quality.":
        v[0]==="Y"&&v[3]!=="Y"?(v[2]==="Y"&&v[1]==="Y"?"Both isolated changes preserved this answer. The combination lost it.":
        v[2]==="Y"?"Restoring Kiswahili search recovers this answer while keeping the English reader question.":
        v[1]==="Y"?"Restoring the Kiswahili reader question recovers this answer while keeping English search.":
        "Only the original path answered correctly. Restoring either stage alone was insufficient."):
        "The search selects a passage. The reader must quote the exact reference from that passage.";
      parent.append(grid,node("p",why+(r.label==="moved"?" The supplied offset was inaccurate. The reference occurs elsewhere in the passage.":"")));
      showPrivate(r);
    }

    const buttons:HTMLButtonElement[]=[];
    filters.forEach(f=>{
      const b=document.createElement("button");
      b.onclick=()=>{filter=f;setList()};
      buttons.push(b);
      get("groups").append(b);
    });
    function setList(){
      const rows=outcomesInView();
      filters.forEach((f,i)=>{
        const count=f==="all"?rows.length:rows.filter(r=>category(r)===f).length;
        buttons[i].textContent=captions[f]+" · "+count;
        buttons[i].setAttribute("aria-pressed",String(f===filter));
      });
      const previous=pick.value;
      selected=rows.filter(r=>filter==="all"||category(r)===filter);
      pick.replaceChildren(...selected.map(r=>new Option("Case "+r.id,String(r.id))));
      if(selected.some(r=>String(r.id)===previous))pick.value=previous;
      showCase();
    }

    const controls=cells.map(key=>{
      const b=document.createElement("button");
      b.id="tr-path-"+key;
      b.onclick=()=>{cell=key;filter=key==="00"?"all":"loss";render()};
      get("options").append(b);
      return b;
    });
    function render(){
      const block=group(),base=block.cells["00"],target=block.cells[cell];
      const original=cell==="00",human=path()==="human",n=block.n;
      for(const method of ["e5","bm25"]){
        get(method).setAttribute("aria-pressed",String(method===engine));
      }
      put("denom",n+" questions");
      cells.forEach((c,i)=>{
        const row=controls[i],s=block.cells[c];
        const bars=node("div","","tr-bars");
        bars.setAttribute("aria-hidden","true");
        for(const amount of [s.correct,s.source_hits-s.correct]){
          const fill=node("i");fill.style.width=100*amount/n+"%";bars.append(fill);
        }
        row.replaceChildren(node("span",names[c]),bars,node("b",String(s.correct)));
        row.setAttribute("aria-pressed",String(cell===c));
        row.setAttribute("aria-label",names[c]+", "+s.correct+" correct answers, "+s.source_hits+" correct sources out of "+n);
      });
      put("pick",names[cell]+" · "+engineName());
      put("verdict",verdict());
      get("verdict").classList.toggle("neutral",verdict()!=="Block");
      put("base",base.correct);put("answer",target.correct);
      put("gain",target.gains);put("loss",target.losses);put("net",signed(target.correct-base.correct));
      const compared=cell==="01"?"11":"01";
      const diff=target.correct-block.cells[compared].correct;
      const contrast=diff?Math.abs(diff)+(diff>0?" more":" fewer")+" correct answers than ":"the same number of correct answers as ";
      put("reason",original?"The original question goes to both stages. "+engineName()+" found the designated passage "+base.source_hits+" times. Only "+base.correct+" answers matched the reference.":
        "Search found the right passage "+target.source_hits+" times. This path gave "+contrast+(compared==="11"?"using English at both stages.":"using English only for the reader."));
      put("caveat",original?"This is the comparison baseline. Live approval remains on hold.":human?
        "AfriQA supplied these translations. They show what the wording changes, without testing a translator.":
        target.losses?"The replacement rule blocks a change that loses even one previously correct answer.":"No observed losses. Live approval still requires independent evidence.");
      const int=study.summary.intervals["01-11"];
      put("inference",engine==="e5"&&!human&&scope.value==="all"?
        "With E5, translating only for the reader beat translating both stages by "+points(int.delta)+
        " percentage points across "+study.summary.families+" equally weighted families. Adjusted interval "+int.bounds.map(points).join(" to ")+
        " points from 10,000 paired resamples.":"This comparison is descriptive. The uncertainty estimates apply to E5 with machine translation on the full set.");
      const absent=study.rows.filter(r=>r.label==="absent").length;
      put("limit",(scope.value==="all"?absent+" references cannot be extracted from the designated passage. They remain in the denominator.":absent+" references missing from their passages are excluded here.")+
        " Earlier TyDi studies share "+study.overlap.question_lang+" normalized Kiswahili questions with this study. Live use remains on hold.");
      const e=block.effects;
      put("math","Change in correct answers relative to Kiswahili only · Search "+signed(e.search)+" · Reader "+signed(e.reader)+
        " · Interaction "+signed(e.interaction)+" · Combined "+signed(e.total)+".");
      put("policy",study.local?"Local view · Highlighting shows the selected path’s quoted span. Exports exclude source text.":
        "Verify a download with python3 -m research.afriqa_review FILE.json. The full cohort determines the verdict even if you export only gains.");
      setList();
    }
    get("e5").onclick=()=>{engine="e5";render()};
    get("bm25").onclick=()=>{engine="bm25";render()};
    arm.onchange=scope.onchange=render;
    pick.onchange=showCase;
    get("next").onclick=()=>{pick.selectedIndex++;showCase()};
    get("prev").onclick=()=>{pick.selectedIndex--;showCase()};
    get("reset").onclick=()=>{
      engine="e5";cell="01";arm.value="mt";scope.value="all";filter="loss";pick.replaceChildren();render();
    };
    get("export").onclick=()=>{
      const review={schema:"kipimo.afriqa.review.v1",events_sha256:study.events_sha256,
        engine,wording:path(),scope:scope.value,cell,change:names[cell],comparison:verdict(),
        production:"HOLD",cohort:group(),filter,selected_cases:selected.map(report)};
      const link=document.createElement("a");
      link.href=URL.createObjectURL(new Blob([JSON.stringify(review,null,2)],{type:"application/json"}));
      link.download=["afriqa",engine,path(),cell,scope.value,filter].join("-")+".json";
      link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
    };
    render();
  }
}
