// Independently executable TypeScript interpretation of the published slot grammar.
namespace Service {
  export interface Ride {trip:string; route:string; stop:string; time:string; sequence:number}
  export interface Schedule {grammar:Record<string,Record<string,string[]>>; day:string; demo:Ride[]}
  export interface Query {trip:string|null; question:string; language:string; service_date:string; snapshot_date:string}
  interface Parsed {kind:string; slots:Record<string,string>}
  export type Output = {status:"abstain";reason:string;answer:null} |
    {status:"quoted"; reason:string; answer:{source:string; service_date:string; departure_time:string;offset_days:number;route:string}};
  const fields: Record<string,string> = {
    trip:"#?([0-9]{1,16})", route:"#?([0-9]{1,8})",stop:"#?([0-9]{1,16})",
    after:"((?:[0-3][0-9]|4[0-7]):[0-5][0-9](?::[0-5][0-9])?)"
  };
  const order=(text:string)=>{
    const [h,m,s=0]=text.split(":").map(Number);
    return h*3600+m*60+s;
  };
  const no=(reason:string):Output=>({status:"abstain",reason,answer:null});
  export class Resolver {
    private readonly patterns:{lang:string;kind:string;keys:string[];rx:RegExp}[]=[];
    private readonly trips=new Map<string,Ride>();
    private readonly lines=new Map<string,Ride[]>();
    constructor(private readonly config:Schedule){
      for(const [lang,intents] of Object.entries(config.grammar)){
        for(const [kind,layouts] of Object.entries(intents)){
          for(const layout of layouts){
            const keys:string[]=[];
            const body=layout.toLowerCase().split(/\{([a-z]+)\}/).map((segment,i)=>{
              if(i%2===0)return segment.replace(/[.*+?^$()|[\]\\]/g,"\\$&");
              keys.push(segment);
              return fields[segment];
            }).join("");
            this.patterns.push({lang,kind,keys,rx:new RegExp("^"+body+"$")});
          }
        }
      }
      for(const row of config.demo){
        if(this.trips.has(row.trip)) throw Error("Duplicate trip");
        this.trips.set(row.trip,row);
        const key=row.route+"/"+row.stop;
        if(!this.lines.has(key))this.lines.set(key,[]);
        this.lines.get(key)!.push(row);
      }
      for(const list of this.lines.values()) list.sort((a,b)=>order(a.time)-order(b.time));
    }
    parse(lang:string,text:string):Parsed|null{
      if(text.length>256||!text||/[^a-zA-Z0-9 #,:?]/.test(text))return null;
      const norm=text.toLowerCase().trim().replace(/ +/g," ").replace(/ *\?$/,"");
      const found:Parsed[]=[];
      for(const {lang:l,kind,keys,rx} of this.patterns){
        if(l!==lang)continue;
        const parts=rx.exec(norm);
        if(parts) found.push({kind,slots:Object.fromEntries(keys.map((k,i)=>[k,parts[i+1]]))});
      }
      return found.length===1?found[0]:null;
    }
    lookup(q:Query):Output{
      if(!q||Object.keys(q).sort().join(",")!=="language,question,service_date,snapshot_date,trip"
        ||[q.language,q.question,q.snapshot_date,q.service_date].some(v=>typeof v!=="string")
        ||(q.trip!==null&&(typeof q.trip!=="string"||q.trip.length>16||!q.trip||/\D/.test(q.trip))))return no("schema");
      if(q.service_date!==this.config.day||q.snapshot_date!==this.config.day)return no("date_mismatch");
      const intent=this.parse(q.language,q.question);
      if(!intent)return no("unsupported");
      const {kind,slots}=intent;
      if(q.trip!==null&&q.trip!==slots.trip)return no("trip_conflict");
      let chosen:Ride|undefined;
      if(kind==="trip"){
        chosen=this.trips.get(slots.trip);
        if(!chosen||chosen.stop!==slots.stop||chosen.route!==slots.route)return no("no_exact_origin");
      }else{
        const list=this.lines.get(slots.route+"/"+slots.stop);
        if(!list)return no("no_exact_origin");
        const minimum=order(slots.after);
        const i=list.findIndex(v=>order(v.time)>minimum);
        if(i<0)return no("no_later_service");
        if(list[i].time===list[i+1]?.time)return no("ambiguous");
        chosen=list[i];
      }
      return {status:"quoted",reason:kind,answer:{
        source:[chosen.trip,chosen.sequence,chosen.stop].join("/"),
        service_date:this.config.day,departure_time:chosen.time,
        offset_days:Math.floor(order(chosen.time)/86400),route:chosen.route
      }};
    }
  }
}
declare const module:{exports:unknown};
if(typeof module!=="undefined"&&typeof document==="undefined")module.exports=Service;
