"use strict";
const $=id=>document.getElementById(id);
let state=null,busy=false,lastData="",lastFocus=0,initial=true,projectId="",teamId="",agentId="",view="projects",tab="activity",item=null;
let navPage=0,detailPage=0,navPages=1,detailPages=1,navFocus=false,lastNav="",lastHeader="",lastContent="";
let query="",searchResults=[],searchTotal=0,searchPending=false,searchSerial=0,searchTimeout;
const states={pending:{label:"Pending",prefix:"Waiting for",symbol:""},active:{label:"Working",prefix:"Working on",symbol:""},idle:{label:"Idle",prefix:"Idle",symbol:"–"},blocked:{label:"Blocked",prefix:"Blocked by",symbol:"Ⅱ"},done:{label:"Done",prefix:"Done",symbol:"✓"},failed:{label:"Failed",prefix:"Failed",symbol:"×"}};
const typeIcons={project:"▱",team:"◇",agent:"○",event:"↗",image:"▧",message:"↔",tags:"#",profile:"○"};

let motionActive=null,motionQueue=[],passivePending=false;
const reduceMotion=matchMedia("(prefers-reduced-motion: reduce)");
const motionTargets=[".nav-header",".nav-list",".detail-header",".detail-tabs",".detail-content"];
function targetsFor(kind){if(kind==="nav-page")return [".nav-list"];if(kind==="detail-page"||kind==="tab")return [".detail-content"];if(["agent","detail","search","search-results","search-input"].includes(kind))return [".detail-header",".detail-tabs",".detail-content"];return motionTargets}
function passiveRender(){if(motionActive){passivePending=true;updateTimers()}else render()}
function finishMotion(current){
 if(motionActive!==current)return;
 motionActive=null;document.documentElement.classList.remove("floor-motion");delete document.documentElement.dataset.motion;
 if(motionQueue.length){const next=motionQueue.splice(0);startMorph(next);return}
 if(passivePending){passivePending=false;render()}
}
function startMorph(batch){
 const apply=()=>{for(const entry of batch)entry.action()};
 if(reduceMotion.matches||!state){apply();if(passivePending){passivePending=false;render()}return}
 const kind=batch[batch.length-1].kind,root=document.documentElement;
 // Live FLIP: preserve geometry without a snapshot layer that blocks input.
 const targets=targetsFor(kind),old=new Map();for(const key of targets){const n=document.querySelector(key);if(n&&n.offsetWidth&&n.offsetHeight)old.set(key,n.getBoundingClientRect())}
 const animations=[];const current={skipTransition(){for(const a of animations)a.cancel()}};motionActive=current;
 root.dataset.motion=kind;apply();
 for(const key of targets){
  const n=document.querySelector(key);if(!n||!n.offsetWidth||!n.offsetHeight||typeof n.animate!=="function")continue;
  const previous=old.get(key),next=n.getBoundingClientRect(),dx=previous?Math.max(-4,Math.min(4,previous.left-next.left)):0,dy=previous?Math.max(-4,Math.min(4,previous.top-next.top)):0;
  const sx=previous?Math.max(.985,Math.min(1,previous.width/next.width)):.99,sy=previous?Math.max(.985,Math.min(1,previous.height/next.height)):.99;
  animations.push(n.animate([{opacity:.72,transform:"translate("+dx+"px,"+dy+"px) scale("+Math.min(sx,.99)+","+Math.min(sy,.99)+")"},{opacity:1,transform:"none"}],{duration:280,easing:"cubic-bezier(.22,.72,.24,1)"}))
 }
 Promise.allSettled(animations.map(a=>a.finished)).then(()=>finishMotion(current))
}
function morph(action,kind="navigate"){
 if(motionActive){
  motionQueue.push({action,kind});
  // Coalesce the next snapshot, not the state updates: rapid page clicks still count.
  if(kind!=="search-results"&&kind!=="search-input")motionActive.skipTransition?.();return
 }
 startMorph([{action,kind}])
}
reduceMotion.addEventListener?.("change",()=>{if(reduceMotion.matches)motionActive?.skipTransition?.()});

const eventIcons={init:"＋",progress:"↗",edit:"✎",image:"▧",message:"↔",status:"◉"};
const getState=a=>a.state||(a.status==="working"?"active":a.status);
const stateInfo=a=>states[getState(a)]||{label:"Unknown",prefix:"Current task",symbol:"?"};
function el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=String(text);return e}
function add(parent,...children){parent.append(...children);return parent}
function age(ts){const n=Math.max(0,Math.floor((Date.now()-Date.parse(ts))/1000));if(!Number.isFinite(n))return"—";if(n<10)return"just now";if(n<60)return n+"s ago";if(n<3600)return Math.floor(n/60)+"m ago";if(n<86400)return Math.floor(n/3600)+"h ago";return Math.floor(n/86400)+"d ago"}
function elapsed(ts){const n=Math.max(0,Math.floor((Date.now()-Date.parse(ts))/1000));if(!Number.isFinite(n))return"—";if(n<60)return n+"s";if(n<3600)return Math.floor(n/60)+"m "+n%60+"s";if(n<86400)return Math.floor(n/3600)+"h "+Math.floor(n%3600/60)+"m";return Math.floor(n/86400)+"d "+Math.floor(n%86400/3600)+"h"}
function formatted(ts){return new Date(ts).toLocaleString()}
function timeLabel(tag,cls,ts,prefix=""){const t=el(tag,cls,prefix+age(ts));t.dataset.age=ts;t.dataset.prefix=prefix;return t}
function workingTimer(a){const t=el("span","working-duration","Working for "+elapsed(a.state_since||a.started));t.dataset.timer=a.state_since||a.started;return t}

function reported(value){return value&&String(value).trim()?String(value):"Not reported"}
function modelBadge(a){
 const known=!!a.model,b=el("span","model-badge"+(known?"":" unknown"),known?a.model:"Model not reported");
 b.setAttribute("aria-label","Agent model: "+reported(a.model));return b
}
function profileItem(a){
 const fields=[
 ["Model",reported(a.model)],["Reasoning effort",reported(a.reasoning)],["Provider",reported(a.provider)],["Runtime",reported(a.runtime)],
 ["Role",reported(a.role)],["Status",stateInfo(a).label],["Registered",a.started?formatted(a.started):"Not reported"],
 ["Last report",a.last_seen?formatted(a.last_seen):"Not reported"],["Last explicit heartbeat",a.last_heartbeat?formatted(a.last_heartbeat):"Not reported"],
 ["Current task since",a.state_since?formatted(a.state_since):"Not reported"],
 ["Reports",String(a.event_count??0)],["Messages sent",String(a.message_count??0)],["Images shared",String(a.image_count??0)],
 ["Agent ID",a.id]
 ];
 if(["done","failed"].includes(getState(a))&&a.state_since)fields.splice(10,0,["Finished",formatted(a.state_since)]);
 return {type:"profile",ref:"agent:"+a.id,title:a.name+" · Agent info",description:a.purpose,tags:a.tags||[],project_id:a.project_id,team_id:a.team_id,agent_id:a.id,data:{fields}}
}

function updateTimers(){for(const t of document.querySelectorAll("[data-age]")){const value=(t.dataset.prefix||"")+age(t.dataset.age);if(t.textContent!==value)t.textContent=value}for(const t of document.querySelectorAll("[data-timer]")){const value="Working for "+elapsed(t.dataset.timer);if(t.textContent!==value)t.textContent=value}}
function stateIcon(key){const i=el("span","state-icon "+key,states[key]?.symbol||"");i.setAttribute("aria-hidden","true");return i}
function status(a){const key=getState(a);return add(el("span","status "+key),stateIcon(key),el("span","",stateInfo(a).label))}
function empty(symbol,title,description){return add(el("div","empty"),el("span","empty-symbol",symbol),el("strong","",title),el("p","",description))}
function connection(ok){$("connection").textContent=ok?"Live connection":"Reconnecting";$("connection-dot").className="connection-dot "+(ok?"online":"offline")}
function projectName(id){return state?.projects.find(p=>p.id===id)?.name||id}
function teamName(id){return state?.teams.find(t=>t.id===id)?.name||id}
function agentName(id){return state?.agents.find(a=>a.id===id)?.name||id}
function contextName(o){return [projectName(o.project_id),o.team_id?teamName(o.team_id):"",o.agent_id?agentName(o.agent_id):""].filter(Boolean).join(" / ")}
function changeView(next){view=next;document.querySelector(".workspace").dataset.view=next;for(const b of document.querySelectorAll(".view-btn")){const y=b.dataset.view===view;b.classList.toggle("active",y);b.setAttribute("aria-pressed",String(y))}lastNav="";lastContent="";render()}
function clearSearch(renderNow=true){query="";searchResults=[];searchTotal=0;searchPending=false;searchSerial++;clearTimeout(searchTimeout);$("search").value="";$("clear-search").hidden=true;if(renderNow){lastHeader="";lastContent="";detailPage=0;render()}}
function resetDetails(){item=null;tab="activity";detailPage=0;lastHeader="";lastContent=""}
function pickProject(id){clearSearch(false);projectId=id;teamId="";agentId="";navPage=0;navFocus=false;resetDetails();render()}
function pickTeam(id){clearSearch(false);teamId=id;agentId="";navPage=0;navFocus=false;resetDetails();render()}
function pickAgent(id){clearSearch(false);const a=state.agents.find(a=>a.id===id);if(!a)return;projectId=a.project_id;teamId=a.team_id||"";agentId=id;navFocus=true;resetDetails();if(matchMedia("(max-width:820px)").matches)changeView("details");else render()}
function goProjects(){clearSearch(false);projectId="";teamId="";agentId="";navPage=0;resetDetails();if(matchMedia("(max-width:820px)").matches)changeView("projects");else render()}
function goProject(){clearSearch(false);teamId="";agentId="";navPage=0;resetDetails();render()}
function selectContainer(){agentId="";resetDetails();render()}
function reveal(o){
 if(!o)return;clearSearch(false);projectId=o.project_id||"";teamId=state.teams.some(t=>t.id===o.team_id&&t.project_id===projectId)?o.team_id:"";agentId="";
 const a=state.agents.find(a=>a.id===o.agent_id&&a.project_id===projectId&&(!teamId||a.team_id===teamId));
 if(a){agentId=a.id;teamId=a.team_id||teamId}
 if(o.type==="project"){projectId=o.id;teamId="";agentId=""}
 if(o.type==="team"){teamId=o.id;agentId=""}
 if(o.type==="agent"){const agent=state.agents.find(a=>a.id===o.id);if(agent){projectId=agent.project_id;teamId=agent.team_id||"";agentId=agent.id}}
 resetDetails();navPage=0;navFocus=true;
 if(["image","event","message","tags","profile"].includes(o.type)){item=o;tab=o.type==="image"?"images":o.type==="message"?"messages":"activity"}
 if(matchMedia("(max-width:820px)").matches)changeView("details");else render()
}
function eventObject(e){const kind=e.kind==="image"||e.kind==="message"?e.kind:"event";return {ref:kind+":"+e.id,type:kind,id:String(e.id),title:e.text,description:e.detail||e.kind,tags:e.tags||[],project_id:e.project_id,team_id:e.team_id,agent_id:e.agent_id,data:e}}
function openItem(o){item=o;detailPage=0;lastHeader="";lastContent="";render()}
function closeItem(){item=null;detailPage=0;lastHeader="";lastContent="";render()}
function doSearch(text){
 const next=text.trim(),wasSearching=!!query;clearTimeout(searchTimeout);const serial=++searchSerial;$("clear-search").hidden=!next;
 if(!next){morph(()=>{if(serial!==searchSerial)return;query="";searchPending=false;searchResults=[];searchTotal=0;detailPage=0;lastHeader="";lastContent="";render()},"search");return}
 const begin=()=>{if(serial!==searchSerial)return;query=next;searchPending=true;detailPage=0;lastHeader="";if(!wasSearching){searchResults=[];searchTotal=0;lastContent=""}if(matchMedia("(max-width:820px)").matches&&view!=="details")changeView("details");else render()};
 if(!wasSearching)morph(begin,"search");else if(motionActive){motionQueue.push({action:begin,kind:"search-input"})}else begin();
 searchTimeout=setTimeout(async()=>{
  try{const r=await fetch("/api/search?q="+encodeURIComponent(next),{cache:"no-store"});if(!r.ok)throw Error(r.status);const data=await r.json();if(serial!==searchSerial)return;
   morph(()=>{if(serial!==searchSerial)return;query=next;searchResults=data.results;searchTotal=data.total;searchPending=false;detailPage=0;lastHeader="";lastContent="";render()},"search-results")
  }catch(e){if(serial===searchSerial)morph(()=>{if(serial!==searchSerial)return;query=next;searchPending=false;searchResults=[];searchTotal=0;lastHeader="";lastContent="";render()},"search-results")}
 },240)
}
function capacity(box,prop){const s=getComputedStyle(box),h=box.clientHeight-parseFloat(s.paddingTop||"0")-parseFloat(s.paddingBottom||"0"),r=parseFloat(s.getPropertyValue(prop));return Math.max(1,Math.floor(h/(r||67)))}
function pages(n,k){return Math.max(1,Math.ceil(n/k))}
function pagination(prefix,page,num,n,start,end,noun){
 $(prefix+"-page").textContent=(page+1)+" / "+num;$(prefix+"-page-controls").hidden=num<=1;$(prefix+"-prev").disabled=page===0;$(prefix+"-next").disabled=page>=num-1;
 $(prefix+"-footer-text").textContent=n?(num>1?(start+1)+"–"+end+" of ":"")+n+" "+noun:""
}
function tagsLine(o){
 const tags=o.tags||[];if(!tags.length)return null;
 const line=el("div","tag-line");for(const t of tags.slice(0,4)){const b=el("button","tag","#"+t);b.type="button";b.onclick=()=>{$("search").value="#"+t;doSearch("#"+t)};line.append(b)}
 if(tags.length>4){const b=el("button","tag-more","+"+(tags.length-4)+" tags");b.type="button";b.onclick=()=>morph(()=>openItem({type:"tags",ref:o.ref||"",title:"Tags",description:"Tags for "+(o.title||o.name||"selection"),tags:[],project_id:o.project_id||projectId,team_id:o.team_id||teamId,agent_id:agentId,data:{text:tags.map(x=>"#"+x).join(" · ")}}),"detail");line.append(b)}return line
}
function orderedAgents(list){const order={active:0,pending:1,blocked:2,idle:3,done:4,failed:5};return [...list].sort((a,b)=>(order[getState(a)]??9)-(order[getState(b)]??9)||String(b.started||"").localeCompare(String(a.started||""))||a.id.localeCompare(b.id))}
function navEntries(){
 if(!projectId)return state.projects.map(p=>({type:"project",data:p}));
 if(teamId)return orderedAgents(state.agents.filter(a=>a.project_id===projectId&&a.team_id===teamId)).map(a=>({type:"agent",data:a}));
 return [...state.teams.filter(t=>t.project_id===projectId).map(t=>({type:"team",data:t})),...orderedAgents(state.agents.filter(a=>a.project_id===projectId&&!a.team_id)).map(a=>({type:"agent",data:a}))]
}
function navTitle(){
 const p=state.projects.find(p=>p.id===projectId),t=state.teams.find(t=>t.id===teamId),box=$("nav-header"),heading=el("div","nav-heading");
 if(p){const back=el("button","nav-back",t?"‹ "+p.name:"‹ Projects");back.type="button";back.onclick=()=>morph(t?goProject:goProjects,"navigate");heading.append(back)}
 const title=p?(t?t.name:p.name):"Projects",agents=state.agents.filter(a=>(!p||a.project_id===p.id)&&(!t||a.team_id===t.id)),working=agents.filter(a=>getState(a)==="active").length;
 add(heading,el("h1","heading-title",title),el("p","heading-sub",p?(t?"Team · "+agents.length+" agents":state.teams.filter(x=>x.project_id===p.id).length+" teams · "+agents.length+" agents"):state.projects.length+" projects"));
 const stat=el("div","nav-stat");if(working)add(stat,stateIcon("active"),el("span","",working+" working"));box.replaceChildren(heading,stat)
}
function renderNav(){
 const entries=navEntries(),box=$("nav-list"),size=capacity(box,"--nav-row-h");
 if(navFocus){const index=entries.findIndex(e=>e.type==="agent"&&e.data.id===agentId);if(index>=0)navPage=Math.floor(index/size);navFocus=false}
 navPages=pages(entries.length,size);navPage=Math.min(navPage,navPages-1);const start=navPage*size,end=Math.min(start+size,entries.length);
 const compact=entries.map(e=>{const d=e.data;return e.type==="agent"?[e.type,d.id,d.name,d.emoji,d.role,d.purpose,d.state,d.status,d.task,d.state_since,d.model]:[e.type,d.id,d.name,d.description]});
 const sig=JSON.stringify([projectId,teamId,compact,navPage,size,state.projects.length,state.agents.map(a=>[a.id,a.project_id,a.team_id,a.status]).sort((a,b)=>a[0].localeCompare(b[0]))]);if(sig===lastNav){for(const row of box.querySelectorAll(".nav-row[data-type=agent]")){const a=state.agents.find(x=>x.id===row.dataset.id),seen=row.querySelector("[data-age]");const selected=row.dataset.id===agentId;row.classList.toggle("selected",selected);row.setAttribute("aria-pressed",String(selected));if(a&&seen)seen.dataset.age=a.last_seen}return}lastNav=sig;navTitle();
 const fragment=document.createDocumentFragment();pagination("nav",navPage,navPages,entries.length,start,end,projectId?(teamId?"agents":"items"):"projects");
 if(!entries.length)fragment.append(empty("○",projectId?"No agents here yet":"No projects yet",projectId?"Agents can register in this project or team.":"A real project can be created through the Python CLI."));
 for(const {type,data:d} of entries.slice(start,end)){
   const row=el("button","nav-row"+(type==="agent"?" state-"+getState(d):"")+(type==="agent"&&d.id===agentId?" selected":""));row.type="button";row.dataset.type=type;row.dataset.id=d.id;
   const middle=el("div","nav-middle"),end=el("div","nav-end");
   if(type==="agent"){row.onclick=()=>morph(()=>pickAgent(d.id),"agent");row.setAttribute("aria-pressed",String(d.id===agentId));const meta=el("div","nav-meta-line");add(meta,modelBadge(d),el("span","nav-description",d.role||d.purpose));add(middle,el("div","nav-name",d.name),meta,el("div","nav-task",stateInfo(d).prefix+": "+d.task));end.append(status(d));if(getState(d)==="active")end.append(workingTimer(d));else end.append(timeLabel("span","",d.last_seen,"Seen "))}
   else{const matching=state.agents.filter(a=>a.project_id===(type==="project"?d.id:d.project_id)&&(type==="project"||a.team_id===d.id));row.onclick=()=>morph(()=>type==="project"?pickProject(d.id):pickTeam(d.id),"navigate");add(middle,el("div","nav-name",d.name),el("div","nav-description",(type==="team"?"Team · ":"")+matching.length+" agents"+(d.description?" · "+d.description:"")));end.append(el("span","row-arrow","›"));const n=matching.filter(a=>getState(a)==="active").length;if(n)end.append(el("span","",n+" working"))}
   add(row,el("div","avatar "+type+"-icon",type==="agent"?d.emoji:typeIcons[type]),middle,end);fragment.append(row)
 }
 box.replaceChildren(fragment)
}
function makeHeading(icon,title,sub){
 const heading=el("div","detail-heading"),text=el("div","detail-heading-text");add(text,el("h2","heading-title",title),el("p","heading-sub",sub||""));return add(heading,el("div","avatar",icon),text)
}
function renderHeader(scope){
 const p=scope.project,t=scope.team,a=scope.agent,box=$("detail-header");const summary=a?[a.id,a.name,a.emoji,a.role,a.purpose,a.model,a.reasoning,a.provider,a.task,a.state,a.status,a.state_since,a.tags]:null;const itemHeader=item?[item.type,item.ref,item.title,item.description,item.tags,item.project_id,item.team_id,item.agent_id]:null;const sig=JSON.stringify([query,searchPending,searchTotal,itemHeader,p,t,summary]);if(sig===lastHeader){if(a&&!query&&!item){const seen=box.querySelector("[data-age]");if(seen)seen.dataset.age=a.last_seen}return}lastHeader=sig;
 if(query){box.replaceChildren(makeHeading("⌕","Search results",searchPending?"Searching…":searchTotal+" matching records for “"+query+"”"));$("detail-tabs").hidden=true;return}
 if(item){const back=el("button","inline-back","‹ Back");back.type="button";back.onclick=()=>morph(closeItem,"detail");const head=makeHeading(typeIcons[item.type]||"↗",item.title,contextName(item)||item.description||item.ref||"");const line=tagsLine(item);box.replaceChildren(back,head);if(line)box.append(line);$("detail-tabs").hidden=true;return}
 if(!p){box.replaceChildren(makeHeading("▱","Choose a project","Select a project to see its agents and teams."));$("detail-tabs").hidden=true;return}
 const obj=a||t||p,heading=makeHeading(a?a.emoji:t?"◇":"▱",obj.name,a?(a.role?a.role+" · ":"")+a.purpose:obj.description||"");
 const breadcrumb=el("div","breadcrumb",[p.name,t?t.name:"",a?a.name:""].filter(Boolean).join(" / "));box.replaceChildren(breadcrumb,heading);
 if(a){const meta=el("div","agent-meta-strip");meta.append(modelBadge(a));if(a.reasoning)meta.append(el("span","meta-caption",a.reasoning+" effort"));if(a.provider)meta.append(el("span","meta-caption",a.provider));const info=el("button","info-button","Agent info");info.type="button";info.onclick=()=>morph(()=>openItem(profileItem(a)),"detail");meta.append(info);box.append(meta)}
 const line=tagsLine(obj);if(line)box.append(line);
 if(a){const work=el("div","current-work state-"+getState(a)),left=el("div","work-main"),right=el("div","work-end");add(left,el("div","work-label",stateInfo(a).prefix),el("div","current-task",a.task));right.append(status(a));if(getState(a)==="active")right.append(workingTimer(a));right.append(timeLabel("span","seen",a.last_seen,"Seen "));add(work,left,right);box.append(work)}
 $("detail-tabs").hidden=false;
}
function scope(){
 const p=state.projects.find(p=>p.id===projectId),t=state.teams.find(t=>t.id===teamId),a=state.agents.find(a=>a.id===agentId);
 const members=new Set(state.agents.filter(x=>x.project_id===projectId&&(!teamId||x.team_id===teamId)).map(x=>x.id));
 const matches=e=>e.project_id===projectId&&(!teamId||e.team_id===teamId||(e.kind==="message"&&(e.target==="all"||e.target==="team:"+teamId||members.has(e.target))))&&(!agentId||e.agent_id===agentId||(e.kind==="message"&&(e.target===agentId||e.target==="all"||(a?.team_id&&e.target==="team:"+a.team_id))));
 return {project:p,team:t,agent:a,events:p?state.events.filter(matches):[],images:p?state.images.filter(matches):[]}
}
function paginateText(body,text){
 if(body.clientHeight<15)return [text];const parts=[];let cursor=0;
 while(cursor<text.length){let low=1,high=text.length-cursor,best=1;while(low<=high){const mid=Math.floor((low+high)/2);body.textContent=text.slice(cursor,cursor+mid);if(body.scrollHeight<=body.clientHeight+1){best=mid;low=mid+1}else high=mid-1}if(cursor+best<text.length&&best>30){const sample=text.slice(cursor,cursor+best),space=Math.max(sample.lastIndexOf(" "),sample.lastIndexOf("\n"));if(space>best*.75)best=space+1}parts.push(text.slice(cursor,cursor+best));cursor+=best}
 return parts.length?parts:[""]
}
function renderItem(){
 const box=$("detail-content"),sig=JSON.stringify(["item",item,detailPage,box.clientWidth,box.clientHeight]);if(sig===lastContent)return;lastContent=sig;const d=item.data||{},view=el("div","inline-view");
 if(item.type==="profile"&&Array.isArray(d.fields)){
  const columns=box.clientWidth>=540?2:1,rows=capacity(box,"--info-row-h"),size=Math.max(1,rows*columns);detailPages=pages(d.fields.length,size);detailPage=Math.min(detailPage,detailPages-1);const start=detailPage*size,end=Math.min(start+size,d.fields.length),grid=el("div","info-grid "+(columns===2?"two-col":"one-col"));for(const [label,value] of d.fields.slice(start,end)){add(grid,add(el("div","info-card"),el("div","info-label",label),el("div","info-value",value)))}box.replaceChildren(grid);pagination("detail",detailPage,detailPages,d.fields.length,start,end,"fields");return
 }
 if(item.type==="image"&&/^[a-f0-9]{32}\.(png|jpg|gif|webp)$/.test(d.image||"")){
   const frame=el("div","inline-image"),img=el("img","");img.src="/images/"+d.image;img.alt=item.title;frame.append(img);add(view,frame,el("div","inline-caption",[item.ref,d.detail,d.ts?formatted(d.ts):""].filter(Boolean).join(" · ")));box.replaceChildren(view);detailPages=1;detailPage=0;pagination("detail",0,1,1,0,1,"image");return
 }
 const body=el("pre","inline-text");view.append(body);box.replaceChildren(view);
 const text=[d.text||item.title,d.detail||item.description,d.target?"To: "+(d.target_name||d.target):"",d.ts?formatted(d.ts):"",item.ref||""].filter(Boolean).join("\n\n");
 const parts=paginateText(body,text);detailPages=parts.length;detailPage=Math.min(detailPage,detailPages-1);body.textContent=parts[detailPage];pagination("detail",detailPage,detailPages,parts.length,detailPage,detailPage+1,"text pages")
}
function renderSearch(){
 const box=$("detail-content"),size=capacity(box,"--result-row-h");detailPages=pages(searchResults.length,size);detailPage=Math.min(detailPage,detailPages-1);const start=detailPage*size,end=Math.min(start+size,searchResults.length);
 const sig=JSON.stringify(["search",searchPending&&searchResults.length===0,searchResults,detailPage,size]);if(sig===lastContent)return;lastContent=sig;
 const fragment=document.createDocumentFragment();
 if(searchPending&&!searchResults.length)fragment.append(empty("⌕","Searching…","Looking through your local workspace."));
 else if(!searchResults.length)fragment.append(empty("⌕","Nothing found","Try a name, phrase or #tag."));
 else for(const o of searchResults.slice(start,end)){
   const row=el("button","result-row");row.type="button";row.dataset.ref=o.ref;row.onclick=()=>morph(()=>reveal(o),"reveal");const body=el("div","event-main");add(body,el("div","result-type",o.type+" · "+contextName(o)),el("div","event-title",o.title),el("div","result-tags",(o.tags||[]).slice(0,4).map(t=>"#"+t).join(" ")||o.description));add(row,el("div","event-icon",typeIcons[o.type]||"↗"),body,el("span","row-arrow","›"));fragment.append(row)
 }
 box.replaceChildren(fragment);pagination("detail",detailPage,detailPages,searchResults.length,start,end,"results");
 if(searchTotal>searchResults.length)$("detail-footer-text").textContent+=" · Refine to see more"
}
function renderContent(sc){
 if(query){renderSearch();return}
 if(item){renderItem();return}
 const box=$("detail-content"),messages=sc.events.filter(e=>e.kind==="message");$("tab-activity-count").textContent=sc.events.length;$("tab-messages-count").textContent=messages.length;$("tab-images-count").textContent=sc.images.length;
 for(const b of document.querySelectorAll("[data-tab]")){const yes=b.dataset.tab===tab;b.classList.toggle("active",yes);b.setAttribute("aria-selected",String(yes))}
 const collection=tab==="activity"?sc.events:tab==="messages"?messages:sc.images;
 const size=capacity(box,tab==="messages"?"--message-row-h":"--event-row-h");detailPages=pages(collection.length,size);detailPage=Math.min(detailPage,detailPages-1);const start=detailPage*size,end=Math.min(start+size,collection.length);
 const sig=JSON.stringify([projectId,teamId,agentId,tab,collection,detailPage,size]);if(sig===lastContent)return;lastContent=sig;const fragment=document.createDocumentFragment();
 if(!sc.project)fragment.append(empty("▱","Your projects","Choose a project to view its agents, teams and work."));
 else if(!collection.length)fragment.append(empty(tab==="images"?"▧":tab==="messages"?"↔":"↗",tab==="images"?"No shared images yet":tab==="messages"?"No messages yet":"No activity yet","New reports from your agents appear here."));
 else for(const e of collection.slice(start,end)){
  const row=el("button",tab==="messages"?"message-row":"event-row");row.type="button";row.dataset.ref=eventObject(e).ref;row.onclick=()=>morph(()=>openItem(eventObject(e)),"detail");
  const content=el("div","event-main"),by=el("div","event-byline");add(by,el("strong","",e.emoji+" "+e.name),el("span","",tab==="messages"?"→ "+(e.target_name||e.target):"· "+e.kind));add(content,by,el("div","event-title",e.text),el("div","event-desc",(e.tags||[]).slice(0,3).map(t=>"#"+t).join(" ")||e.detail||""));add(row,el("div","event-icon",eventIcons[e.kind]||"●"),content,timeLabel("time","event-time",e.ts));fragment.append(row)
 }
 box.replaceChildren(fragment);pagination("detail",detailPage,detailPages,collection.length,start,end,tab==="activity"?"events":tab)
}
function render(){
 if(!state)return;
 if(initial){initial=false;if(state.projects.length===1)projectId=state.projects[0].id}
 if(projectId&&!state.projects.some(p=>p.id===projectId)){projectId="";teamId="";agentId="";clearSearch(false);resetDetails()}
 if(teamId&&!state.teams.some(t=>t.id===teamId&&t.project_id===projectId)){teamId="";agentId=""}
 if(agentId&&!state.agents.some(a=>a.id===agentId&&a.project_id===projectId)){agentId=""}
 if(item?.type==="profile"){const a=state.agents.find(a=>a.id===item.agent_id);if(a)item=profileItem(a)}
 renderNav();const sc=scope();renderHeader(sc);renderContent(sc);updateTimers()
}
async function refresh(){
 if(busy)return;busy=true;
 try{const r=await fetch("/api/state",{cache:"no-store"});if(!r.ok)throw Error(r.status);const data=await r.json();const sig=JSON.stringify([data.projects,data.teams,data.agents,data.events,data.images,data.focus]);state=data;connection(true);
  if(!data.focus)lastFocus=0;
  if(data.focus&&data.focus.revision!==lastFocus){const first=initial;lastFocus=data.focus.revision;lastData=sig;initial=false;if(first)reveal(data.focus.object);else morph(()=>reveal(data.focus.object),"reveal")}
  else if(sig!==lastData){lastData=sig;passiveRender()}else updateTimers()
 }catch(e){connection(false)}finally{busy=false}
}
$("search-form").onsubmit=e=>{e.preventDefault();doSearch($("search").value)};
$("search").oninput=()=>doSearch($("search").value);
$("clear-search").onclick=()=>morph(()=>clearSearch(),"search");
for(const b of document.querySelectorAll("[data-tab]"))b.onclick=()=>morph(()=>{tab=b.dataset.tab;item=null;detailPage=0;lastHeader="";lastContent="";render()},"tab");
for(const b of document.querySelectorAll(".view-btn"))b.onclick=()=>morph(()=>changeView(b.dataset.view),"view");
$("nav-prev").onclick=()=>morph(()=>{navPage=Math.max(0,navPage-1);render()},"nav-page");
$("nav-next").onclick=()=>morph(()=>{navPage=Math.min(navPages-1,navPage+1);render()},"nav-page");
$("detail-prev").onclick=()=>morph(()=>{detailPage=Math.max(0,detailPage-1);render()},"detail-page");
$("detail-next").onclick=()=>morph(()=>{detailPage=Math.min(detailPages-1,detailPage+1);render()},"detail-page");
const observer=new ResizeObserver(()=>requestAnimationFrame(passiveRender));observer.observe($("nav-list"));observer.observe($("detail-content"));
refresh();setInterval(refresh,2000);setInterval(updateTimers,1000);
