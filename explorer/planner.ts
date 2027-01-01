// Use integer ratios for the one-sided clean-sample boundary, including exact ties.
namespace Planner {
  function excludes(size:number, n:number, losses:number) {
    if(size-n<losses) return true;
    const steps=Math.min(n,losses), gap=Math.max(n,losses);
    let numerator=20n, denominator=1n;
    for(let i=0;i<steps;i++){
      numerator*=BigInt(size-gap-i);
      denominator*=BigInt(size-i);
      if(numerator<=denominator) return true;
    }
    return false;
  }

  export function minimum(size:number, limit:number) {
    let lo=0, hi=size;
    while(lo<hi){
      const n=Math.floor((lo+hi)/2);
      if(excludes(size,n,limit+1))hi=n;
      else lo=n+1;
    }
    return lo;
  }

  export function bound(size:number, draws:number) {
    let lo=0, hi=size-draws;
    while(lo<hi){
      const mid=Math.ceil((lo+hi)/2);
      if(excludes(size,draws,mid))hi=mid-1;
      else lo=mid;
    }
    return lo;
  }

  type Source="reader"|"search"|"custom";
  type Order="drop"|"old"|"new";
  const num=(n:number)=>n.toLocaleString("en-US");
  const count=(n:number,word:string)=>num(n)+" "+word+(n===1?"":"s");
  const loss=(n:number)=>num(n)+(n===1?" loss":" losses");
  function chance(size:number,n:number,errors:number){
    if(errors===0||n===0)return "0%";
    if(size-n<errors)return "100%";
    let miss=1;
    for(let i=0;i<errors;i++)miss*=(size-n-i)/(size-i);
    const pct=100*(1-miss);
    if(pct>=99.95)return ">99.9%";
    if(pct<0.05)return "<0.1%";
    return pct.toFixed(1)+"%";
  }

  export function mount(study:Priority.Study) {
    const get=(id:string)=>document.getElementById("ra-"+id)!;
    const input=(id:string)=>get(id) as HTMLInputElement;
    const btn=(id:string)=>get(id) as HTMLButtonElement;
    const put=(id:string,value:string)=>get(id).textContent=value;
    const slider=input("draws"), order=get("order") as HTMLSelectElement;
    const limits=[...get("limits").querySelectorAll("button")];
    const options:Source[]=["reader","search","custom"];
    let source:Source="reader", limit=4;
    let packet="", filename="";
    function example(name:"reader"|"search", ids:number[], k:number,n:number) {
      const group=study.cohorts[name];
      const lost=(id:number)=>/^Y[^Y]/.test(group.rows[id].result);
      const prefix=ids.slice(0,k).filter(lost).length;
      const found=ids.slice(k,k+n).filter(lost).length;
      const tail=ids.length-k, left=group.summary.losses-prefix;
      put("context",name==="search"?"Historical replay · English search":"Historical replay · Kiswahili reader");
      put("opening","The first "+k+" ranked checks found "+prefix+" of "+group.summary.losses+" lost answers. That left "+left+" among "+tail+" changes.");
      put("follow","Next "+n+" in ranked order");
      put("observed",loss(found)+" found");
      put("after",loss(left-found)+" still outside the review.");
      put("uniform",count(n,"random check")+" instead");
      put("chance",chance(tail,n,left)+" chance");
      put("expect","Chance of finding at least one more loss. Expected count "+(n*left/tail).toFixed(2)+" given the known outcomes.");
      put("block","Update blocked · All "+group.summary.losses+" known losses count toward the release decision.");
    }

    function draw(fit:boolean) {
      const isOwn=source==="custom";
      const part=source==="custom"?null:study.cohorts[source];
      const size=part?part.summary.changed:input("size").valueAsNumber;
      const k=part?Math.ceil(size/10):input("target").valueAsNumber;
      get("values").hidden=!isOwn;
      get("replay").hidden=isOwn;
      put("source",isOwn?"Custom · One group":source==="reader"?"AfriQA · Reader":"TyDi QA · Search");
      for(const name of options)btn(name).setAttribute("aria-pressed",String(name===source));
      for(const b of limits)b.setAttribute("aria-pressed",String(Number(b.textContent)===limit));
      const bad=![size,k].every(Number.isInteger)||size<1||size>10000||k<0||k>size;
      get("calc").hidden=bad;
      get("error").hidden=!bad;
      slider.disabled=bad||k===size;
      btn("match").disabled=bad;
      btn("export").disabled=bad;
      get("steps").hidden=bad;
      if(bad){
        packet="";
        put("error","Enter 1 to 10,000 changed cases. Priority cases must be a whole number from zero to the batch size.");
        for(const key of ["value","needed","time","explain"])put(key,"");
        return;
      }
      const rest=size-k, needed=minimum(rest,limit);
      slider.max=String(rest);
      if(fit)slider.value=String(needed);
      const n=Number(slider.value), unseen=bound(rest,n), total=k+n;
      put("value",num(n));
      btn("match").disabled=n===needed;
      put("needed","Minimum for this limit · "+num(needed));
      put("number",num(total));
      put("unit","of "+num(size)+" changes to review");
      put("k",num(k));put("n",num(n));put("left",num(rest-n));
      get("first").style.width=100*k/size+"%";
      get("part").style.width=100*n/size+"%";
      put("condition",rest===n?"Every change will be checked.":n===0?"No random evidence about the remainder.":"If the random sample contains no losses");
      put("result","95% upper bound · "+loss(unseen));
      put("note",n<needed?"Above your limit. Plan "+count(needed-n,"more random check")+" before you start.":
          "This meets your limit of "+loss(limit)+" outside the review. Any observed loss still blocks the update.");
      const minutes=input("minutes");
      const duration=total*minutes.valueAsNumber;
      put("time",!minutes.value||!minutes.validity.valid?"Use 1–120 minutes":
        (duration>=60?num(Math.floor(duration/60))+" h ":"")+(duration%60||!duration?(duration%60)+" min":"")+" total");

      // Build the export from unlabelled signals alone.
      const ids=part?Priority.rank(part.rows.map(({id,old,new:next,change})=>({id,old,new:next,change})),order.value as Order):
        Array.from({length:size},(_,i)=>i+1);
      if(source!=="custom")example(source,ids,k,n);
      const group=source==="reader"?"sw":source==="search"?"en":"example";
      const batch="demo-"+source;
      filename="kipimo-"+source+".json";
      packet=JSON.stringify({batch,groups:[{name:group,targeted:k,random:n,limit,ids}]},null,2);
      btn("export").disabled=total===0;
      put("explain",total===0?"Choose at least one review to export a batch.":isOwn?
        "The export uses placeholder IDs from 1 to "+num(size)+". Replace them with your priority order. Keep customer conversations in your existing review system.":
        "This file contains the ranked queue IDs and your planned counts. It excludes answer text and labels. Use My batch for your own review.");
      put("command","python3 -m kipimo.review plan build/"+filename+" build/check");
      put("verify","python3 -m kipimo.review verify build/"+filename+" build/check/plan.json JUDGMENTS.json --pin PIN");
    }
    function choose(next:Source){
      source=next;
      draw(true);
    }
    for(const name of options)btn(name).onclick=()=>choose(name);
    for(const b of limits)b.onclick=()=>{limit=Number(b.textContent);draw(true)};
    for(const key of ["size","target"])input(key).oninput=()=>draw(true);
    slider.oninput=()=>draw(false);
    order.onchange=()=>draw(false);
    input("minutes").oninput=()=>draw(false);
    btn("match").onclick=()=>draw(true);
    btn("reset").onclick=()=>{
      input("size").value="500"; input("target").value="50";
      input("minutes").value="2";limit=4;order.value="drop";draw(true);
    };
    btn("explore").onclick=()=>{
      const jump=(id:string)=>document.getElementById(id)!;
      jump("priority-tab").click();
      jump("pq-"+source).click();
      jump("pq-"+order.value).click();
      const range=jump("pq-count") as HTMLInputElement;
      range.value=String(Math.ceil(Number(range.max)/10)+Number(slider.value));
      range.dispatchEvent(new Event("input"));
      range.focus();jump("pq-title").scrollIntoView({block:"start"});
    };
    btn("export").onclick=()=>{
      if(!packet)return;
      const a=document.createElement("a");
      a.href=URL.createObjectURL(new Blob([packet],{type:"application/json"}));
      a.download=filename;a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),1200);
      (get("steps") as HTMLDetailsElement).open=true;
    };
    draw(true);
  }
}
if(typeof module!=="undefined"&&typeof document==="undefined")Object.assign(module.exports as object,{Planner});
