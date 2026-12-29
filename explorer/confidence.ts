// Controls change a descriptive replay. The recorded decision stays frozen.
namespace Confidence {
  type Language = "en" | "sw";
  type Counts = [number, number, number]; // intact quotes, exact, removed quotes
  type Paths = Record<string, {baseline:number; correct:number; gains:number; losses:number}>;
  interface Cohort {
    grid:number[];
    n: number;
    locked: number;
    diagnostic: string;
    curves: Record<Language, Counts[][]>;
    bounds: Record<string, [number,number]>;
  }
  export interface Study {
    pilot:Cohort; primary:Cohort;
    paths: Record<Language, Paths>;
  }
  const get = (id:string) => document.getElementById(id)!;
  const write = (id:string, value:string|number) => { get(id).textContent = String(value); };
  const percent = (n:number) => (100*n).toFixed(1)+"%";
  const sign = (v:number) => Math.abs(v)<.05 ? "0.0" : (v>0?"+":"")+v.toFixed(1);
  export function calculate(n:number, base:Counts, selected:Counts, share:number) {
    const [quoted,correct,unsupported]=selected;
    const lost=base[1]-correct;
    const saved=base[2]-unsupported;
    return {lost, saved, coverage:quoted/n, success:correct+n-unsupported,
      risk:quoted+unsupported ? (quoted+unsupported-correct)/(quoted+unsupported) : null,
      cutoff:lost+saved ? lost/(lost+saved) : null,
      delta:(share*saved-(1-share)*lost)/n};
  }
  function chart(id:string, pieces:[number,string,string][], total:number){
    const bar=get(id);
    const list=get(id+"-legend");
    bar.replaceChildren(); list.replaceChildren();
    for(const [count,cls,label] of pieces){
      const span=document.createElement("span");
      span.className=cls; span.style.width=(100*count/total)+"%";
      const key=document.createElement("span");
      const dot=document.createElement("i"); dot.className=cls;
      const amount=document.createElement("b"); amount.textContent=String(count);
      key.append(dot,amount," "+label);
      list.append(key); bar.append(span);
    }
  }
  export function mount(study:Study){
    let language:Language="en";
    const threshold=get("confidence") as HTMLInputElement;
    const share=get("absence") as HTMLInputElement;
    const system=get("retriever") as HTMLSelectElement;
    const path=get("upgrade-path") as HTMLSelectElement;
    const cohort=get("cohort-select") as HTMLSelectElement;
    const selected=()=>cohort.value==="pilot" ? study.pilot : study.primary;
    const languageName = (lang:Language) => lang==="en" ? "English" : "Kiswahili";
    function viewPath(){
      const body=get("path-rows");
      body.replaceChildren();
      for(const lang of ["en","sw"] as const){
        const p=study.paths[lang][path.value];
        const row=document.createElement("tr");
        for(const v of [languageName(lang),p.baseline,p.correct,p.gains,p.losses]){
          const td=document.createElement("td");
          td.textContent=String(v); row.append(td);
        }
        body.append(row);
      }
    }
    function render(){
      const idx=Number(system.value);
      const current=selected();
      const {locked:frozen,n}=current;
      const cut=current.grid[Number(threshold.value)];
      const weight=Number(share.value)/100;
      const group=current.curves[language][idx];
      const choice=group[Number(threshold.value)];
      const [a,c,b]=choice;
      const stats=calculate(n,group[0],choice,weight);
      for(const lang of ["en","sw"])get("conf-"+lang).setAttribute("aria-pressed",String(lang===language));
      write("confidence-value",cut+"%");
      threshold.setAttribute("aria-valuetext",cut+"%");
      write("absence-value",share.value+"%");
      write("cohort",languageName(language)+" · "+n+" questions, each tested twice");
      write("experiment-mode",idx===1&&cut===frozen&&weight===.5 ? "Locked setting" : "What if");
      write("coverage",percent(stats.coverage));
      write("quote-risk",stats.risk===null?"No quotes":percent(stats.risk));
      write("correct-actions",stats.success+" / "+(n*2));
      chart("intact-bar",[[c,"ok-band","correct"],[a-c,"error-band","wrong"],[n-a,"skip-band","withheld"]],n);
      chart("removed-bar",[[n-b,"ok-band","withheld"],[b,"error-band","unsupported"]],n);
      write("prevented",stats.saved);
      write("foregone",stats.lost);
      write("benefit",sign(stats.delta*100));
      const [keyword,dense]=current.curves[language].map(curve=>curve[Number(threshold.value)]);
      const difference=(1-weight)*(dense[1]-keyword[1])+weight*(keyword[2]-dense[2]);
      const change=100*difference/n;
      const gap=get("method-delta");
      gap.dataset.change=sign(change);
      gap.textContent=Math.abs(change)<.05?"about the same number of":Math.abs(change).toFixed(1)+(change>0?" more":" fewer");
      write("switch-point",stats.cutoff===null?
        "Both policies have the same success count under each condition.":
        stats.cutoff===1 ? "Always extracting wins unless every source is missing, when both policies tie." :
        stats.cutoff===0 ? "The rule keeps every correct answer. It helps whenever some sources are missing." :
        "The two policies break even at "+percent(stats.cutoff)+" missing sources. Above that share, withholding wins on this sample.");
      write("mix-caption","Change in correct decisions per 100 questions versus always extracting, at "+share.value+"% missing sources.");
      const box=get("benefit-box"); box.classList.toggle("below",stats.delta<0);
      const [lo,hi]=current.bounds[language], [l,h]=current.bounds[language+"_coverage"];
      write("frozen-note",frozen===0 ?
        "At 0% confidence the original rule changed no answers. The interval collapsed to zero, so it cannot establish an improvement." :
        "At "+frozen+"% confidence with E5 and equal condition weights, the "+languageName(language)+
        " interval for change in correct decisions is "+sign(100*lo)+" to "+sign(100*hi)+
        " points. The interval for coverage with the source present is "+percent(l)+" to "+percent(h)+".");
    }
    function reset(){
      const current=selected();
      write("test-status",current.diagnostic);
      threshold.max=String(current.grid.length-1);
      system.value="1"; threshold.value=String(current.grid.indexOf(current.locked));
      share.value="50"; render();
    }
    for(const lang of ["en","sw"] as const)get("conf-"+lang).addEventListener("click",()=>{language=lang;render()});
    for(const slider of [threshold,share])slider.addEventListener("input",render);
    system.addEventListener("change",render);
    path.addEventListener("change",viewPath);
    get("conf-reset").addEventListener("click",reset);
    cohort.addEventListener("change",reset);
    viewPath(); reset();
  }
}
