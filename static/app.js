"use strict";
const $ = id => document.getElementById(id);
let lot="demo", data=null, selected=null, page="overview", busy=false, requestId=0, toastTimer, displayedReservation=null;
let referenceData=null, calSlots=[], drawing=null;
const escape = v => String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const labelKind=k=>({standard:"Standard",accessible:"Accessible",ev:"EV charging"}[k]||k);
const fmtTime=t=>new Date(t*1000).toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"});
const fmtDate=t=>new Date(t*1000).toLocaleString();
const statusTitle=s=>s==="review"?"Needs review":s[0].toUpperCase()+s.slice(1);
function toast(message,error=false){
  $("toast").textContent=message;$("toast").classList.toggle("error",error);$("toast").hidden=false;
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>$("toast").hidden=true,5000);
}
function alertAt(id,message){$(id).textContent=message;$(id).hidden=!message;}
async function api(path,body){
  const response=await fetch(path,body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{cache:"no-store"});
  const json=await response.json();if(!response.ok)throw Error(json.error||"Request failed.");return json;
}
function showPage(next){
  page=next;["overview","calibration","history"].forEach(id=>$(id).hidden=id!==next);
  document.querySelectorAll(".nav").forEach(el=>el.classList.toggle("active",el.dataset.page===next));
  $("crumb").textContent=({overview:"Overview",calibration:"Camera setup",history:"Activity history"})[next];
  if(next==="history") renderHistory();
  window.scrollTo({top:0,behavior:"instant"});
}
async function refresh(forceFrame=false){
  const id=++requestId,currentLot=lot;
  try{
    const result=await api("/api/dashboard?lot="+currentLot);
    if(id!==requestId||currentLot!==lot)return;
    const changed=forceFrame||!data||data.lot!==result.lot||data.updated!==result.updated;
    data=result;alertAt("alert","");render(changed);
  }catch(err){
    if(id!==requestId)return;
    if(currentLot==="camera"){
      lot="demo";$("lot").value="demo";selected=null;
      toast("Camera lot is not configured. Upload an empty reference image first.",true);showPage("calibration");await refresh(true);
    }else alertAt("alert",err.message);
  }
}
function render(newFrame=true){
  if(!data)return;
  $("modeLabel").textContent=lot==="demo"?"DEMO ENVIRONMENT":"CAMERA WORKSPACE";
  $("cameraSubtitle").textContent=lot==="demo"?"Synthetic overhead view · Demo lot":data.name+" · Last uploaded frame";
  $("cameraBadge").textContent=lot==="demo"?"SIMULATED":"IMAGE ANALYSIS";
  $("simulate").hidden=lot!=="demo";$("scanButton").hidden=lot!=="camera";
  $("total").textContent=data.total;
  ["available","occupied","reserved"].forEach(k=>$(k).textContent=data.counts[k]);
  const pct=Math.round(data.counts.occupied/data.total*100);
  $("occupancyNote").textContent=pct+"% of total capacity";
  $("ratio").textContent=pct+"%";
  $("reviewNote").textContent=data.counts.review?data.counts.review+" additional spaces need review":"Active reservations";
  if(displayedReservation&&!data.spaces.some(s=>s.reservation?.code===displayedReservation)){displayedReservation=null;$("reservationInfo").hidden=true;}
  if(newFrame)$("frame").src="/api/frame?lot="+lot+"&v="+Date.now();
  $("updated").textContent="Last scan "+fmtTime(data.updated);
  renderOverlay();renderRecommendation();renderDetails();renderTrend();renderEvents();renderHistory();
}
function renderOverlay(){
  $("overlay").replaceChildren();
  for(const s of data.spaces){
    const b=document.createElement("button");b.className="space-overlay "+s.status+(selected===s.id?" selected":"");
    b.style.left=s.x*100+"%";b.style.top=s.y*100+"%";b.style.width=s.w*100+"%";b.style.height=s.h*100+"%";
    b.setAttribute("aria-label",s.id+" "+statusTitle(s.status));b.title=s.id+" · "+statusTitle(s.status);
    const t=document.createElement("span");t.textContent=s.id;b.append(t);
    b.onclick=()=>{selected=s.id;renderOverlay();renderDetails();};
    $("overlay").append(b);
  }
}
function recommendation(){
  return data?.spaces.filter(s=>s.kind===$("parkingType").value&&s.status==="available").sort((a,b)=>a.distance-b.distance||a.id.localeCompare(b.id))[0];
}
function renderRecommendation(){
  const s=recommendation();$("reserveBest").disabled=!s||busy;
  $("recommendation").innerHTML=s?'<div><small>RECOMMENDED SPACE</small><strong>'+escape(s.id)+'</strong></div><div class="rec-distance"><b>'+s.distance+' m</b> from entrance</div>':'<div><small>NO MATCHING SPACE</small><strong style="font-size:19px">Unavailable</strong><p class="small-note">Select another parking type or scan again.</p></div>';
}
function renderDetails(){
  const s=data?.spaces.find(s=>s.id===selected);
  if(!s){$("detail").className="detail-empty";$("detail").textContent="No space selected";$("detailHint").textContent="Select any space on the camera view.";return;}
  $("detailHint").textContent="Space "+s.id;
  $("detail").className="detail-content";
  $("detail").innerHTML='<div class="detail-row"><span>Physical / reservation status</span><span class="tag '+s.status+'">'+statusTitle(s.status)+'</span></div>'+
    '<div class="detail-row"><span>Type</span><b>'+labelKind(s.kind)+'</b></div><div class="detail-row"><span>Entrance distance</span><b>'+s.distance+' m</b></div>'+
    '<div class="detail-row"><span>Changed pixels</span><b>'+Math.round(s.score*100)+'%</b></div>'+
    (s.reservation?'<div class="detail-row"><span>Reservation code</span><b>'+escape(s.reservation.code)+'</b></div><div class="detail-row"><span>Expires</span><b>'+fmtTime(s.reservation.expires)+'</b></div>':'')+
    '<div class="detail-actions"></div>';
  const actions=$("detail").querySelector(".detail-actions");
  const button=(name,fn,cls="secondary")=>{const el=document.createElement("button");el.className=cls;el.textContent=name;el.disabled=busy;el.onclick=fn;actions.append(el);};
  if(s.status==="available")button("Reserve space",()=>reserve(s),"primary");
  if(s.reservation)button("Cancel reservation",()=>action("/api/release",{slot:s.id},"Reservation cancelled."));
  if(lot==="demo")button("Simulate change",()=>action("/api/simulate",{slot:s.id},"Demo space updated."));
  if(s.uncertain){const p=document.createElement("p");p.className="small-note";p.textContent="Near the detection threshold. Verify this space before relying on the result.";actions.append(p);}
}
function renderTrend(){
  $("trend").replaceChildren();
  for(const sample of data.samples){
    const wrap=document.createElement("div");wrap.className="bar-wrap";
    const bar=document.createElement("div");bar.className="bar";bar.style.height=(100*sample.occupied/sample.total)+"%";
    wrap.title=fmtDate(sample.ts)+": "+sample.occupied+"/"+sample.total+" occupied";
    wrap.append(bar);$("trend").append(wrap);
  }
}
const eventLabel=e=>({calibrated:"Lot calibrated",arrived:"Reserved vehicle arrived",occupied:"Space occupied",available:"Space available",reserved:"Space reserved",released:"Reservation cancelled",expired:"Reservation expired"}[e.action]||e.action);
function renderEvents(){
  $("recentEvents").innerHTML=data.events.slice(0,4).map(e=>'<div class="event"><i class="event-dot '+escape(e.action)+'"></i><div><strong>'+escape(eventLabel(e))+'</strong><small>'+escape(e.slot)+" · "+escape(e.detail)+'</small></div><time>'+fmtTime(e.ts)+'</time></div>').join("")||'<p class="small-note">No events yet.</p>';
}
function renderHistory(){
  if(!data)return;
  $("historyLot").textContent=data.name;$("exportLink").href="/api/export?lot="+lot;
  const filter=$("eventFilter").value;
  const events=data.events.filter(e=>filter==="all"||e.action===filter);
  $("historyRows").innerHTML=events.map(e=>'<tr><td>'+escape(fmtDate(e.ts))+'</td><td>'+escape(e.slot)+'</td><td>'+escape(eventLabel(e))+'</td><td>'+escape(e.detail)+'</td></tr>').join("")||'<tr><td colspan="4">No matching events.</td></tr>';
}
function setBusy(value){
  busy=value;$("simulate").disabled=value;$("scanButton").disabled=value;$("lot").disabled=value;$("resetDemo").disabled=value;$("saveCalibration").disabled=value;
  if(data){renderDetails();renderRecommendation();}
}
async function action(path,body,message){
  if(busy)return;setBusy(true);alertAt("alert","");
  try{
    ++requestId;data=await api(path,{...body,lot});render(true);if(message)toast(message);
  }catch(e){toast(e.message,true);}finally{setBusy(false);}
}
async function reserve(s){
  if(!s||busy)return;setBusy(true);
  try{
    ++requestId;const r=await api("/api/reserve",{lot,kind:s.kind,slot:s.id,minutes:10});data=r.dashboard;selected=r.slot;displayedReservation=r.code;
    $("reservationInfo").hidden=false;$("reservationInfo").textContent="Reserved "+r.slot+" · Code "+r.code+" · Until "+fmtTime(r.expires);
    render(false);toast("Space "+r.slot+" reserved.");
  }catch(e){toast(e.message,true);await refresh();}finally{setBusy(false);}
}
function readFile(file){
  return new Promise((resolve,reject)=>{
    if(!file)return reject(Error("Choose an image."));
    if(file.size>12_000_000)return reject(Error("Image must be under 12 MB."));
    const r=new FileReader();r.onload=()=>resolve(r.result);r.onerror=()=>reject(Error("Could not read the image."));r.readAsDataURL(file);
  });
}
function displayReference(src){
  referenceData=src;calSlots=[];$("calStage").hidden=false;$("calEmpty").hidden=true;$("referenceImage").src=src;renderCalSlots();alertAt("calAlert","");
}
function renderCalRects(){
  $("calOverlay").replaceChildren();
  for(const s of [...calSlots,...(drawing?[{...drawing,id:"",temp:true}]:[])]){
    const el=document.createElement("div");el.className="cal-rect"+(s.temp?" temp":"");el.style.left=s.x*100+"%";el.style.top=s.y*100+"%";el.style.width=s.w*100+"%";el.style.height=s.h*100+"%";
    const text=document.createElement("span");text.textContent=s.id;el.append(text);$("calOverlay").append(el);
  }
}
function renderCalSlots(){
  renderCalRects();$("slotCount").textContent=calSlots.length;$("calSlots").replaceChildren();
  if(!calSlots.length){$("calSlots").innerHTML='<p class="small-note">Draw spaces on the reference image to configure their IDs, types and distances.</p>';return;}
  calSlots.forEach((s,i)=>{
    const div=document.createElement("div");div.className="cal-slot";
    div.innerHTML='<label>Space ID<input maxlength="18" data-key="id" value="'+escape(s.id)+'"></label><label>Type<select data-key="kind"><option value="standard">Standard</option><option value="accessible">Accessible</option><option value="ev">EV charging</option></select></label><label>Distance (m)<input type="number" min="0" max="10000" data-key="distance" value="'+s.distance+'"></label><button class="secondary delete-slot">Remove</button>';
    div.querySelector("select").value=s.kind;
    div.querySelectorAll("[data-key]").forEach(input=>input.onchange=()=>{s[input.dataset.key]=input.dataset.key==="distance"?Number(input.value):input.value;renderCalRects();});
    div.querySelector("button").onclick=()=>{calSlots.splice(i,1);renderCalSlots();};$("calSlots").append(div);
  });
}
function coordinates(e){
  const r=$("calOverlay").getBoundingClientRect();
  return {x:Math.min(1,Math.max(0,(e.clientX-r.left)/r.width)),y:Math.min(1,Math.max(0,(e.clientY-r.top)/r.height))};
}
let startPoint=null;
$("calOverlay").addEventListener("pointerdown",e=>{
  if(!referenceData||busy||e.button!==0)return;
  startPoint=coordinates(e);drawing={...startPoint,w:0,h:0};$("calOverlay").setPointerCapture(e.pointerId);e.preventDefault();
});
$("calOverlay").addEventListener("pointermove",e=>{
  if(!startPoint)return;const p=coordinates(e);drawing={x:Math.min(startPoint.x,p.x),y:Math.min(startPoint.y,p.y),w:Math.abs(startPoint.x-p.x),h:Math.abs(startPoint.y-p.y)};renderCalRects();
});
$("calOverlay").addEventListener("pointerup",e=>{
  if(!startPoint)return;
  const p=coordinates(e);drawing={x:Math.min(startPoint.x,p.x),y:Math.min(startPoint.y,p.y),w:Math.abs(startPoint.x-p.x),h:Math.abs(startPoint.y-p.y)};
  if(drawing.w>=.025&&drawing.h>=.025){
    let n=1;while(calSlots.some(s=>s.id==="S"+String(n).padStart(2,"0")))n++;
    calSlots.push({...drawing,id:"S"+String(n).padStart(2,"0"),kind:"standard",distance:10*n});
  }else toast("Draw a larger space.",true);
  startPoint=null;drawing=null;renderCalSlots();
});
$("calOverlay").addEventListener("pointercancel",()=>{startPoint=null;drawing=null;renderCalRects();});
document.querySelectorAll(".nav").forEach(b=>b.onclick=()=>showPage(b.dataset.page));
document.querySelectorAll("[data-goto]").forEach(b=>b.onclick=()=>showPage(b.dataset.goto));
$("lot").onchange=()=>{lot=$("lot").value;selected=null;$("reservationInfo").hidden=true;refresh(true);};
$("parkingType").onchange=()=>{$("reservationInfo").hidden=true;renderRecommendation();};
$("reserveBest").onclick=()=>reserve(recommendation());
$("simulate").onclick=()=>action("/api/simulate",{},"Synthetic camera frame updated.");
$("resetDemo").onclick=async()=>{
  if(!confirm("Restore the initial demo scene and clear its reservations?"))return;
  lot="demo";$("lot").value="demo";selected=null;$("reservationInfo").hidden=true;await action("/api/reset-demo",{},"Demo scene reset.");};
$("scanButton").onclick=()=>$("scanInput").click();
$("scanInput").onchange=async e=>{
  try{const image=await readFile(e.target.files[0]);await action("/api/scan",{image},"Camera image analyzed.");}catch(err){toast(err.message,true);}e.target.value="";
};
$("referenceInput").onchange=async e=>{try{displayReference(await readFile(e.target.files[0]));}catch(err){alertAt("calAlert",err.message);}e.target.value="";};
$("referenceImage").onerror=()=>{alertAt("calAlert","Could not display this image. Choose JPEG, PNG or WebP.");referenceData=null;$("calStage").hidden=true;$("calEmpty").hidden=false;};
$("undoSlot").onclick=()=>{calSlots.pop();renderCalSlots();};
$("clearSlots").onclick=()=>{calSlots=[];renderCalSlots();};
$("loadDemoReference").onclick=async()=>{try{const resp=await fetch("/api/reference?lot=demo");if(!resp.ok)throw Error("Reference unavailable.");const blob=await resp.blob();const file=new File([blob],"demo.jpg",{type:"image/jpeg"});displayReference(await readFile(file));}catch(e){alertAt("calAlert",e.message);}};
$("threshold").oninput=()=>$("thresholdValue").textContent=$("threshold").value+"%";
$("saveCalibration").onclick=async()=>{
  if(busy)return;if(!referenceData||!calSlots.length){alertAt("calAlert","Upload an empty image and draw at least one space.");return;}
  if(data?.has_camera&&!confirm("Replace the camera lot's spaces and clear its reservations?"))return;
  setBusy(true);alertAt("calAlert","");
  try{
    ++requestId;data=await api("/api/calibrate",{name:$("lotName").value,slots:calSlots,threshold:Number($("threshold").value)/100,image:referenceData});lot="camera";$("lot").value=lot;selected=null;$("reservationInfo").hidden=true;render(true);showPage("overview");toast("Camera lot calibrated.");
  }catch(e){alertAt("calAlert",e.message);}finally{setBusy(false);}
};
$("eventFilter").onchange=renderHistory;
setInterval(()=>{if(!busy&&page!=="calibration")refresh();},10000);
refresh(true);
