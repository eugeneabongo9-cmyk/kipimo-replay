namespace Playground {
  type Counts={correct:number;miss:number;unsafe:number};
  export interface Lab {
    config:Service.Schedule;
    evaluation:{
      routes:number;stops:number;summary:{total:number;scores:{v2:Counts;v3:Counts}};
      boundary:{total:number;counts:{ambiguous:number;next_day:number}};
      counts:Record<string,Record<string,Record<string,Partial<Counts>>>>;
    }
  }
  const get=(id:string)=>document.getElementById(id)!;
  const input=(id:string)=>get(id) as HTMLInputElement;
  const cases:Record<string,[string,string,string,string,boolean]>={
    later:["after","26","507","16:29",false],
    exact:["trip","26","507","7401",false],
    conflict:["trip","26","507","7402",false],
    midnight:["after","26","507","23:00",false],
    tie:["after","8","301","08:29",false],
    stale:["trip","02","91","0102",true]
  };
  const reasons:Record<string,string>={
    ambiguous:"Two trips leave at the same time. Enter a trip number to choose one.",
    no_later_service:"No later departure is listed for this route and stop on this service day.",
    unsupported:"Use one of the supported question forms for the selected language. Include a route, stop and trip or time.",
    trip_conflict:"The supplied trip ID conflicts with the question. Clear it or enter the matching ID.",
    date_mismatch:"This snapshot is from the wrong day. Turn off the stale date to retry.",
    no_exact_origin:"No entry matches these identifiers. Check the route, stop and any leading zeros.",
    schema:"The optional trip ID must be one to sixteen digits."
  };
  const reasonsSw:Record<string,string>={
    ambiguous:"Kuna safari mbili kwa wakati mmoja. Tumia nambari ya safari kuchagua moja.",
    no_later_service:"Hakuna safari nyingine ya njia hii kutoka kituo hiki katika ratiba ya siku hiyo.",
    unsupported:"Tumia mojawapo ya mifano. Taja njia, kituo na nambari ya safari au muda.",
    trip_conflict:"Nambari ya safari hailingani na swali. Iondoe au uweke nambari sahihi.",
    date_mismatch:"Tarehe ya ratiba hailingani na tarehe ya safari.",
    no_exact_origin:"Hakuna safari inayolingana. Hakikisha nambari zote ni sahihi.",
    schema:"Tumia tarakimu moja hadi kumi na sita kwa nambari ya safari."
  };
  const format=(n:number)=>n.toLocaleString("en-US");
  function clock(raw:string){
    const [h,m,s]=raw.split(":");
    return String(Number(h)%24).padStart(2,"0")+":"+m+(s==="00"?"":":"+s);
  }
  export function mount({config,evaluation}:Lab){
    const resolver=new Service.Resolver(config);
    const field=get("ask-trip") as HTMLTextAreaElement;
    const template=get("phrase") as HTMLSelectElement;
    const meta=input("meta-trip"), stale=input("old-day");
    let language="en",preset="later";
    const examples=Array.from(document.querySelectorAll<HTMLButtonElement>("[data-preset]"));
    function render(){
      const req:Service.Query={language,trip:meta.value===""?null:meta.value,question:field.value,
        service_date:config.day,snapshot_date:stale.checked?"20260414":config.day};
      const outcome=resolver.lookup(req);
      const parsed=resolver.parse(language,req.question);
      const result=get("lab-result");
      result.classList.toggle("refused",outcome.answer===null);
      const sw=language==="sw";
      result.lang=language;
      get("lab-status").textContent=outcome.answer?(sw?"Muda wa kuondoka":"Scheduled departure"):(sw?"Hakuna hakikisho":"Withheld");
      get("lab-clock").textContent=outcome.answer?clock(outcome.answer.departure_time):(sw?"Hakuna jibu":"No answer");
      get("lab-offset").textContent=outcome.answer?.offset_days?(sw?"SIKU INAYOFUATA":"NEXT DAY"):"";
      const source=outcome.answer?.source.split("/")[0];
      get("lab-result-text").textContent=outcome.answer?
        (sw?"Safari ":"Trip ")+source+(sw?" · Njia ":" · Route ")+outcome.answer.route+(sw?" · Kituo ":" · Stop ")+parsed!.slots.stop:
        (sw?reasonsSw:reasons)[outcome.reason];
      get("lab-source").textContent=outcome.answer?(sw?"Chanzo ":"Source ")+outcome.answer.source+" · "+outcome.answer.departure_time:outcome.reason;
      const body=get("lab-rows");
      body.replaceChildren();
      for(const ride of config.demo){
        const row=document.createElement("tr");
        const chosen=ride.trip===source;
        if(chosen)row.className="matched";
        for(const value of [(chosen?"✓ ":"")+ride.trip,ride.route,ride.stop,
           clock(ride.time)+(Number(ride.time.slice(0,2))>=24?" +1":"")]){
          const td=document.createElement("td"); td.textContent=value; row.append(td);
        }
        body.append(row);
      }
      get("lab-json").textContent=JSON.stringify({request:req,response:outcome},null,2);
      get("slot-info").textContent=parsed?Object.entries(parsed.slots).map(([k,v])=>k+" "+v).join("   ·   "):"No supported pattern";
      for(const el of examples)el.setAttribute("aria-pressed",String(preset===el.dataset.preset));
    }
    function choose(key:string){
      preset=key;
      const [kind,route,stop,value,isStale]=cases[key];
      const slots:Record<string,string>={route,stop,[kind]:value};
      const pattern=config.grammar[language][kind][0];
      field.value=pattern.replace(/\{([a-z]+)\}/g,(_,slot)=>slots[slot])+"?";
      field.lang=language;
      meta.value=key==="conflict"?"7401":kind==="trip"?value:"";
      stale.checked=isStale; template.value="";
      render();
    }
    function setLanguage(lang:string){
      language=lang;
      for(const id of ["en","sw"])get("lab-"+id).setAttribute("aria-pressed",String(id===lang));
      template.replaceChildren(new Option(lang==="en"?"More ways to ask":"Njia nyingine za kuuliza",""));
      for(const forms of Object.values(config.grammar[language])){
        for(const pattern of forms){
          const question=pattern.replace("{trip}","7401").replace("{route}","26").replace("{stop}","507").replace("{after}","16:29")+"?";
          template.add(new Option(question,question));
        }
      }
      choose(preset||"later");
    }
    for(const lang of ["en","sw"])get("lab-"+lang).addEventListener("click",()=>setLanguage(lang));
    for(const btn of examples)btn.addEventListener("click",()=>choose(btn.dataset.preset!));
    template.addEventListener("change",()=>{
      if(!template.value)return;
      field.value=template.value;meta.value="";stale.checked=false;preset="";render();
    });
    for(const el of [field,meta,stale])el.addEventListener("input",()=>{preset="";template.value="";render()});
    get("reset-query").addEventListener("click",()=>choose("later"));
    const scores=evaluation.summary.scores;
    get("lab-total").textContent=format(scores.v3.correct)+" / "+format(evaluation.summary.total);
    get("lab-change").textContent=format(scores.v3.correct-scores.v2.correct)+" more correct outcomes than the earlier guard, across "+evaluation.routes+" routes and "+evaluation.stops+" origin stops.";
    get("lab-edges").textContent=format(evaluation.boundary.total);
    const count=evaluation.boundary.counts;
    get("lab-edges-note").textContent=format(count.next_day)+" next-day answers and "+count.ambiguous+" tied departures. Every result agreed with the SQL check.";
    setLanguage("en");
  }
}
