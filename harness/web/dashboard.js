"use strict";
const $ = id => document.getElementById(id);
const key = new URLSearchParams(location.hash.slice(1)).get("key") || sessionStorage.qaKey || "";
if (key) sessionStorage.qaKey = key;
history.replaceState(null, "", "/");
const stateNames = {STARTING:"Khởi động", INSTALLING:"Cài đặt và xác minh APK", INSPECTING:"Quan sát màn hình",
  PLANNING:"Lập kế hoạch", REVIEWING:"Rà soát kế hoạch", RUNNING:"Đang chạy", PLANNED:"Đã lập kế hoạch",
  COMPLETED:"Đã kết thúc", ERROR:"Lỗi", INTERRUPTED:"Đã dừng", QUOTA_PAUSED:"Chờ quota",
  NOT_RUN:"Chưa chạy", ACTIVE:"Đang xử lý", PASS:"PASS", FAIL:"FAIL", BLOCKED:"Bị chặn", NEEDS_REVIEW:"Cần xem lại"};
const modes = {requirements:"Theo yêu cầu", explore:"Khám phá APK", regression:"Hồi quy"};
const done = new Set(["PLANNED","COMPLETED","ERROR","INTERRUPTED","QUOTA_PAUSED"]);
let info, project, assets=[], sections=[], devices=[], mode="requirements", page="welcome", editing=false;
let savedPlan, currentRun, selectedCase, selectedFrame, timer, generation=0, imageUrl, loading=0;
const sources = new Set();
const date = t => new Date(t*1000).toLocaleString("vi-VN");
function node(tag,text,cls) {
  const el=document.createElement(tag);
  if (text!=null) el.textContent=text;
  if (cls) el.className=cls;
  return el;
}
function button(text,fn,cls) {
  const el=node("button",text,cls);
  el.type="button";
  el.onclick=()=>task(fn);
  return el;
}
function badge(state) { return node("span",stateNames[state]||state,"badge "+state); }
function option(text,value) { return new Option(text,value); }
function fail(e) {
  $("error").textContent=e.message || String(e);
  $("error").hidden=false;
}
async function task(fn,message) {
  $("error").hidden=true;
  if (message) {
    loading++;
    $("busy").textContent=message;
    $("busy").hidden=false;
  }
  try { await fn(); } catch(e) { fail(e); }
  finally { if (message && !--loading) $("busy").hidden=true; }
}
async function api(path,data={},binary=false) {
  const file=data instanceof Blob;
  const r=await fetch("/api/"+path,{method:"POST", headers:{"X-QA-Token":key,
    "Content-Type":file?"application/octet-stream":"application/json"},body:file?data:JSON.stringify(data)});
  if(binary && r.ok) return r.blob();
  const response=await r.json();
  if(!r.ok) throw new Error(response.error || "Yêu cầu thất bại.");
  return response;
}
async function overview() {
  info=await api("overview");
  $("project").replaceChildren(...info.projects.map(p=>option(p.name,p.id)));
  if(!info.projects.some(p=>p.id===project)) project=info.projects[0]?.id;
  if(project) $("project").value=project;
  $("rename").disabled=!project;
  $("health").textContent=["Claude CLI "+(info.claude?"✓":"· thiếu"),"ADB "+(info.adb?"✓":"· thiếu"),
    "APK · "+(info.apk_tool||"thiếu Build-Tools")].join("\n");
  $("quota").textContent=info.quota?"Kiểm tra quota đang bật":"Kiểm tra quota đã tắt";
  $("features").replaceChildren(...Object.entries(info.taxonomy).map(([k,v])=>option(v[0],k)));
  $("live").hidden=!currentRun && !info.active;
}
function changePage(name) {
  generation++;
  clearTimeout(timer);
  if(imageUrl) URL.revokeObjectURL(imageUrl);
  page=project?name:"welcome";
  for(const section of document.querySelectorAll("main>section")) section.hidden=section.id!==page;
  for(const item of document.querySelectorAll("nav button")) item.classList.toggle("on",item.dataset.page===page);
  window.scrollTo(0,0);
}
async function go(name) {
  if(name==="monitor" && (currentRun||info.active)) return monitor(currentRun||info.active);
  changePage(name);
  if(page==="library") await listKnowledge();
  if(page==="history") {
    await overview();
    const runs=info.runs.filter(r=>r.project===project);
    $("runs").replaceChildren(...runs.map(r=>{
      const b=button(r.feature,()=>monitor(r.id),"item");
      b.append(node("small",date(r.created)+" · "+modes[r.mode]+" · "+r.id.slice(0,8)),badge(r.state));
      return b;
    }));
    if(!runs.length) $("runs").textContent="Dự án chưa có phiên kiểm thử.";
  }
}
async function selectProject(id) {
  project=id;
  currentRun=null;
  sources.clear();
  sections=[]; assets=[];
  for(const k of ["note","feature","path","query"]) $(k).value="";
  for(const k of ["qa","physical","replace"]) $(k).checked=false;
  $("map").replaceChildren();
  await overview();
  if (!project) return changePage("welcome");
  $("projectName").textContent=info.projects.find(p=>p.id===project).name;
  for(const [k,v] of Object.entries(info.config)) $(k).value=v;
  changePage("setup");
  reusePlan(null);
  setMode("requirements");
  await refreshAssets();
  await scan();
}
function editor(edit) {
  editing=edit;
  $("editorTitle").textContent=edit?"Đổi tên dự án":"Dự án mới";
  $("editName").value=edit?$("projectName").textContent:"";
  $("editor").showModal();
  $("editName").focus();
}
async function save(name,edit) {
  const p=await api("save",{name,project:edit?project:null});
  if(edit) { await overview(); $("projectName").textContent=p.name; }
  else await selectProject(p.id);
}
function reusePlan(status) {
  savedPlan=status?.id;
  $("savedPlan").hidden=!savedPlan;
  document.querySelector(".modes").hidden=$("scope").hidden=$("settings").parentElement.hidden=!!savedPlan;
  $("savedPlan").replaceChildren();
  $("plan").hidden=!!savedPlan||mode==="explore";
  if(savedPlan) {
    $("savedPlan").append(node("p","Dùng nguyên kế hoạch "+status.feature+" · "+savedPlan.slice(0,8)+
      ". Chọn APK và thiết bị. Claude sẽ thực thi các case đã duyệt."),
      button("Quay lại lập kế hoạch mới",()=>{reusePlan(null); setMode(mode);}));
    $("next").textContent="Tạo phiên mới với kế hoạch đã lưu.";
    deviceInfo();
  }
}
function setMode(next) {
  if(savedPlan) reusePlan(null);
  mode=next;
  for(const item of document.querySelectorAll("[data-mode]")) item.classList.toggle("on",item.dataset.mode===mode);
  $("requirements").hidden=mode==="explore";
  $("regression").hidden=mode!=="regression";
  $("explore").hidden=mode!=="explore";
  $("plan").hidden=mode==="explore";
  $("picked").textContent="Đã chọn "+sources.size+" nguồn hồi quy. Có thể thêm PRD hiện hành bên dưới.";
  $("next").textContent=mode==="explore"?"Cần APK và thiết bị Android.":"Chỉ lập kế hoạch không cần APK hoặc thiết bị. Mỗi lần chạy tạo một phiên mới.";
}
async function refreshAssets(kind,id) {
  const pid=project;
  const result=await api("project",{project});
  if (pid!==project) return;
  assets=result.assets;
  for(const key of ["apk","prd"]) {
    const el=$(key), old=el.value;
    const list=assets.filter(a=>a.kind===key);
    el.replaceChildren(option(key==="apk"?"Chọn bản QA":"Không chọn tài liệu",""),
      ...list.map(a=>option(a.name+" · "+(a.version||"")+" · "+date(a.created),a.id)));
    el.value=(kind===key?id:old)||"";
  }
  if(kind==="prd" || !kind) await loadSections();
  packageInfo();
  renderImports();
}
function packageInfo() {
  const apk=assets.find(a=>a.id===$("apk").value);
  $("package").textContent=apk?apk.package+" · "+apk.version+" ("+apk.versionCode+") · SHA-256 "+apk.sha256.slice(0,12):"Có thể bỏ qua nếu chỉ lập kế hoạch.";
}
async function upload(kind,file) {
  const pid=project;
  const a=await api("upload?"+new URLSearchParams({project,kind,name:file.name}),file);
  if(pid!==project) return;
  await refreshAssets(kind,a.id);
  if(kind==="csv") mapping(a);
}
function selectedSections() {
  return [...document.querySelectorAll("#sections input:checked")].map(c=>Number(c.value));
}
function countText() {
  const ids=selectedSections();
  const body=[...ids.map(i=>sections[i].body),$("note").value.trim()].filter(Boolean).join("\n\n");
  $("length").textContent=[...body].length.toLocaleString("vi-VN")+" / 24.000 ký tự";
  const keys=new Set(ids.flatMap(i=>sections[i].features));
  $("suggestions").replaceChildren(...[...keys].map(k=>button(k,()=>$("feature").value=k)));
}
async function loadSections() {
  const asset=$("prd").value;
  const data=asset?await api("sections",{project,asset}):[];
  if(asset!==$("prd").value) return;
  sections=data;
  const root=$("sections");
  root.replaceChildren();
  if(data.length) {
    root.append(node("small","Chọn mục cần test. Gợi ý và dòng quy tắc được lọc theo từ khóa, hãy kiểm tra lại văn bản gốc."));
    root.append(button("Chọn tất cả",()=>toggle(true)),button("Bỏ chọn",()=>toggle(false)));
    function toggle(on) { root.querySelectorAll("input").forEach(el=>el.checked=on); countText(); }
    const fits=data.reduce((n,s)=>n+s.body.length+2,0)<=24002;
    for(const [i,s] of data.entries()) {
      const row=node("div",null,"line"), label=node("label",null,"check"), box=node("input");
      box.type="checkbox"; box.checked=fits; box.value=i; box.onchange=countText;
      label.append(box,node("span",s.title+" · dòng "+s.line));
      const d=node("details");
      d.append(node("summary","Xem nội dung · "+s.rules.length+" dòng quy tắc gợi ý"),node("pre",s.body));
      for(const r of s.rules) d.append(node("small","Dòng "+r.line+" · "+r.quote));
      row.append(label,d); root.append(row);
    }
    if(!$("feature").value && data.length===1) $("feature").value=data[0].features[0]||data[0].title;
  }
  countText();
}
async function scan() {
  devices=[];
  $("device").replaceChildren(option("Chọn máy QA",""));
  deviceInfo();
  if(!info.adb) return;
  devices=await api("devices");
  for(const d of devices) {
    const o=option([d.model,d.serial,d.state,d.available?"":"chưa cho phép"].filter(Boolean).join(" · "),d.serial);
    o.disabled=!d.available;
    $("device").append(o);
  }
  deviceInfo();
}
function deviceInfo() {
  $("qa").checked=$("replace").checked=$("physical").checked=false;
  const device=devices.find(d=>d.serial===$("device").value);
  $("physicalRow").hidden=!device?.physical;
  $("deviceInfo").textContent=device?"Sẽ cài lên "+device.serial+". Kiểm tra đúng máy trước khi chạy.":
    !info.adb?"Chưa thấy adb. Cài Android SDK Platform-Tools.":"Mở emulator hoặc kết nối USB, chấp nhận quyền gỡ lỗi. Máy thật cần thêm serial vào allowed_physical_serials.";
}
async function start(execute) {
  const feature=$("feature").value.trim() || (mode==="explore"?"navigation":"");
  if(!feature && !savedPlan) throw Error("Nhập tính năng cần kiểm thử.");
  if(execute && !$("apk").value) throw Error("Chọn bản APK cần cài.");
  if(execute && !$("device").value) throw Error("Chọn một thiết bị Android.");
  if(execute && devices.find(d=>d.serial===$("device").value)?.physical && !$("physical").checked) throw Error("Xác nhận máy QA thật.");
  const data={project,execute,mode,plan:savedPlan,feature:feature||"saved",sections:selectedSections(),sources:[...sources],serial:$("device").value};
  for(const k of ["note","prd","apk","model"]) data[k]=$(k).value;
  for(const k of ["qa","physical","replace"]) data[k]=$(k).checked;
  for(const k of ["max_cases","max_actions_per_case","agent_timeout_seconds"]) data[k]=Number($(k).value);
  const run=await api("start",data);
  $("qa").checked=$("replace").checked=$("physical").checked=false;
  if(savedPlan) { reusePlan(null); setMode(mode); }
  await monitor(run.id);
}
function renderImports() {
  const root=$("imports"); root.replaceChildren();
  for(const a of assets.filter(a=>a.kind==="csv")) {
    const row=node("div",null,"line");
    row.append(node("strong",a.name),node("small",a.imported?a.imported.count+" · "+a.imported.kind:"Chưa nhập"));
    row.append(button("Ánh xạ cột",()=>mapping(a)));
    if(a.imported) row.append(button("Gỡ khỏi tìm kiếm",async()=>{
      await api("kb",{project,asset:a.id,exclude:true}); sources.clear();
      await refreshAssets("csv"); await listKnowledge();
    }));
    root.append(row);
  }
}
function mapping(a) {
  const root=$("map"); root.replaceChildren(node("strong",a.name));
  const kind=node("select");
  kind.setAttribute("aria-label","Loại dữ liệu");
  kind.append(option("Test case","testcase"),option("Bug","bug"));
  kind.value=a.imported?.kind || "testcase"; root.append(kind);
  const selectors={};
  for(const col of info.columns) {
    const label=node("label",col+(["id","title","feature"].includes(col)?" *":""));
    const el=node("select");
    el.append(option("Bỏ qua",""),...a.columns.map(c=>option(c,c)));
    el.value=a.imported?.mapping[col]||a.columns.find(c=>c.toLowerCase()===col)||"";
    selectors[col]=el;
    label.append(el); root.append(label);
  }
  root.append(button("Nhập vào dự án",async()=>{
    const mapping=Object.fromEntries(Object.entries(selectors).filter(([,e])=>e.value).map(([k,e])=>[k,e.value]));
    await api("kb",{project,asset:a.id,mapping,kind:kind.value});
    root.replaceChildren(); sources.clear();
    await refreshAssets("csv"); await listKnowledge();
  },"primary wide"));
}
async function listKnowledge() {
  const result=await api("kb",{project,query:$("query").value});
  const root=$("matches"); root.replaceChildren();
  $("count").textContent=result.count+" nguồn trong chỉ mục, gồm 30 mẫu chung. Hiển thị tối đa 50 kết quả.";
  for(const r of result.items) {
    const row=node("div",null,"line"), title=node("label",null,"check");
    if(r.kind!=="bug_pattern") {
      const box=node("input"); box.type="checkbox"; box.checked=sources.has(r.id);
      box.onchange=()=>{ if(box.checked) sources.add(r.id); else sources.delete(r.id); updatePicked(); };
      title.append(box);
    }
    title.append(node("strong",r.title));
    row.append(title,node("small",[r.kind,r.feature,r.id].join(" · ")));
    for(const k of ["steps","expected","actual","check"]) if(r[k]) row.append(node("small",k+" · "+r[k]));
    root.append(row);
  }
  updatePicked();
}
function updatePicked() { $("use").textContent="Test hồi quy ("+sources.size+")"; }
function fileButton(id,name,text) {
  return button(text||name,async()=>{
    const blob=await api("download",{id,name},true), a=node("a");
    a.href=URL.createObjectURL(blob); a.download=name.split("/").pop(); a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  });
}
async function monitor(id) {
  changePage("monitor");
  currentRun=id; selectedCase=null; selectedFrame=null; $("live").hidden=false;
  for(const k of ["controls","progress","cases","caseDetail","files","coverage","timeline","runTitle","runLabel"]) $(k).replaceChildren();
  await poll(id,generation);
}
async function poll(id,seq) {
  if(seq!==generation) return;
  const data=await api("run",{id});
  if(seq!==generation) return;
  const {spec,status,cases}=data;
  const finished=done.has(status.state);
  const count=cases.filter(c=>!["ACTIVE","NOT_RUN"].includes(c.status)).length;
  $("runTitle").textContent=spec.feature;
  $("runLabel").textContent=[spec.project_name,modes[spec.mode],id.slice(0,8)].join(" / ");
  const controls=$("controls");
  controls.replaceChildren();
  if(status.state==="PLANNED") controls.append(button("Chạy kế hoạch này",async()=>{
    if(project!==status.project) await selectProject(status.project);
    reusePlan(status); await go("setup");
  },"primary"));
  if(!finished) controls.append(button("Dừng phiên",async()=>{await api("stop",{id}); await monitor(id);}));
  else if(!["COMPLETED","PLANNED"].includes(status.state)) {
    controls.append(button("Tiếp tục",async()=>{
      if(spec.execute && !confirm("Xác nhận máy "+spec.serial+" vẫn là máy QA riêng và dữ liệu đã sẵn sàng. Case dở dang sẽ được đánh dấu cần xem lại.")) return;
      await api("resume",{id}); await monitor(id);
    },"primary"));
  }
  const progress=$("progress"), meter=node("progress");
  meter.max=cases.length||1; meter.value=count;
  progress.replaceChildren(badge(status.state),node("strong","  "+count+" / "+cases.length+" case đã xử lý"),meter);
  const counts=node("div",null,"wrap");
  for(const label of new Set(cases.map(c=>c.status))) {
    const b=badge(label); b.textContent+=" · "+cases.filter(c=>c.status===label).length;
    counts.append(b);
  }
  progress.append(counts,node("small",date(status.created)+" · "+spec.settings.model+" · "+(spec.serial||"Chỉ lập kế hoạch")));
  if(spec.plan) progress.append(node("small","Dùng kế hoạch "+spec.plan.slice(0,8)));
  if(spec.apk) progress.append(node("small",spec.apk.name+" · "+spec.apk.package+" · "+spec.apk.version+" · SHA-256 "+spec.apk.sha256));
  if(spec.prd) progress.append(node("small",spec.prd.name+" · mục "+spec.sections.map(i=>i+1).join(", ")+" · SHA-256 "+spec.prd.sha256.slice(0,12)));
  if(status.message) progress.append(node("p",status.message,"hint"));
  if(!spec.grounded) progress.append(node("p","Thiếu yêu cầu hiện hành. Các quan sát cần xác minh.","hint"));
  if(status.state==="COMPLETED" && cases.some(c=>c.status!=="PASS")) progress.append(node("p","Phiên đã kết thúc. Xem trạng thái từng case trước khi kết luận về bản build.","hint"));
  const focus=cases.find(c=>c.id===selectedCase)||cases.find(c=>c.id===data.active)||cases.find(c=>c.status==="FAIL")||cases[0];
  const list=$("cases");
  list.replaceChildren();
  if(!cases.length) list.textContent=finished?"Chưa có kế hoạch.":"Đang chờ kế hoạch được rà soát…";
  if(selectedCase && !finished) list.append(button("Theo dõi case đang chạy",()=>monitor(id)));
  for(const c of cases) {
    const b=button(c.id+" · "+c.title,()=>{selectedCase=c.id; selectedFrame=null; return monitorView(id,seq);},
                   "item"+(focus===c?" on":""));
    b.append(node("small",c.priority+" · "+c.group),badge(c.status)); list.append(b);
  }
  if(focus) renderCase(focus,id);
  else $("caseDetail").textContent="Ảnh và thao tác sẽ xuất hiện khi chạy trên thiết bị.";
  const cov=$("coverage");
  cov.replaceChildren(node("p","Nhóm trong kế hoạch · "+(data.coverage.planned_groups||[]).join(", ")),
    node("p","Nhóm có PASS hoặc FAIL · "+((data.coverage.executed_groups||[]).join(", ")||"Chưa có")));
  for(const gap of data.gaps) cov.append(node("p","Còn thiếu · "+gap,"hint"));
  for(const doubt of data.suspicions) cov.append(node("p","Cần làm rõ · "+doubt));
  const details=node("details"); details.open=!!cov.dataset.open;
  details.ontoggle=()=>{if(details.isConnected) cov.dataset.open=details.open?"yes":"";};
  details.append(node("summary","Đánh giá "+data.applicability.length+" nguồn tham khảo"));
  for(const r of data.applicability) details.append(node("p",[r.source_id,r.decision,r.reason].join(" · ")));
  cov.append(details);
  $("files").replaceChildren(...data.downloads.map(n=>fileButton(id,n)));
  $("timeline").replaceChildren(...data.events.map(e=>node("small",date(e.updated)+" · "+stateNames[e.state]+" "+(e.message||""))));
  if(!finished) timer=setTimeout(()=>task(()=>poll(id,seq)),1800);
}
async function monitorView(id,seq) {
  if(seq!==generation) return;
  clearTimeout(timer);
  await poll(id,++generation);
}
function renderCase(c,id) {
  const root=$("caseDetail");
  const frame=c.frames[selectedFrame??(c.frames.length-1)];
  const keepImage=root.querySelector("img");
  root.replaceChildren(node("h2",c.title),badge(c.status),node("p",c.reason||c.review_reason));
  root.append(node("h3","Các bước"),...c.steps.map((s,i)=>node("p",(i+1)+". "+s)),node("h3","Kết quả mong đợi"),node("p",c.expected));
  if(c.rule_quote) root.append(node("small","Trích yêu cầu · "+c.rule_quote));
  if(c.source_refs.length) root.append(node("small","Tham khảo · "+c.source_refs.join(", ")));
  if(c.uncertainty) root.append(node("p",c.uncertainty,"hint"));
  if(!frame) return;
  const images=node("div",null,"wrap");
  for(const [i,f] of c.frames.entries()) images.append(button(f.obs,()=>{ selectedCase=c.id; selectedFrame=i; renderCase(c,id); },f===frame?"on":""));
  images.append(button("Mới nhất",()=>{selectedFrame=null; renderCase(c,id);}));
  root.append(node("h3","Bằng chứng theo từng bước"), images);
  const action=frame.decision;
  if(action.observed) root.append(node("p","Claude quan sát · "+action.observed));
  if(action.action) root.append(node("strong",[action.action,action.target,action.reason].filter(Boolean).join(" · ")));
  if(action.uncertainty) root.append(node("p",action.uncertainty,"hint"));
  const file=frame.file+".png";
  if(keepImage && keepImage.dataset.file===file && keepImage.src) root.append(keepImage);
  else {
    const img=node("img"); img.alt="Ảnh ứng dụng tại "+frame.obs; img.dataset.file=file; root.append(img);
    task(async()=>{
      const blob=await api("download",{id,name:file},true);
      if(!img.isConnected) return;
      if(imageUrl) URL.revokeObjectURL(imageUrl);
      imageUrl=URL.createObjectURL(blob); img.src=imageUrl;
    });
  }
  const files=node("div",null,"wrap");
  files.append(fileButton(id,file,"Ảnh PNG"),fileButton(id,frame.file+".xml","Cây UI"));
  for(const name of ["step-evidence.json","regression-candidate.json"]) if(c[name]) files.append(fileButton(id,c[name],name));
  root.append(node("small","SHA-256 · "+frame.sha256),files);
}
for(const b of document.querySelectorAll("nav button")) b.onclick=()=>task(()=>go(b.dataset.page));
for(const b of document.querySelectorAll("[data-mode]")) b.onclick=()=>setMode(b.dataset.mode);
$("first").onsubmit=e=>{e.preventDefault();task(()=>save($("firstName").value,false));};
$("editForm").onsubmit=e=>{e.preventDefault();$("editor").close();task(()=>save($("editName").value,editing));};
$("create").onclick=()=>editor(false);
$("rename").onclick=()=>editor(true);
$("cancel").onclick=()=>$("editor").close();
$("refresh").onclick=()=>task(async()=>{await overview(); await scan();});
$("project").onchange=()=>task(()=>selectProject($("project").value));
$("scan").onclick=()=>task(scan);
$("device").onchange=deviceInfo;
$("prd").onchange=()=>task(loadSections);
$("note").oninput=countText;
$("analyze").onclick=()=>task(async()=>{
  const note=$("note").value.trim();
  if(!note) throw Error("Dán văn bản trước khi phân tích.");
  if($("prd").value && !confirm("Đoạn vừa dán sẽ thành một PRD mới và thay thế lựa chọn hiện tại. Tài liệu cũ vẫn được lưu.")) return;
  await upload("prd",new File([note],"PRD-"+Date.now()+".txt",{type:"text/plain"}));
  $("note").value=""; countText();
},"Đang phân tích nội dung…");
$("apk").onchange=()=>{ packageInfo(); deviceInfo(); };
$("addPath").onclick=()=>task(async()=>{
  const a=await api("path",{project,path:$("path").value});
  await refreshAssets("apk",a.id); deviceInfo();
},"Đang đọc và kiểm tra APK…");
for(const kind of ["apk","prd","csv"]) $(kind+"File").onchange=e=>{
  const file=e.target.files[0]; e.target.value="";
  if(file) task(async()=>{await upload(kind,file); if(kind==="apk") deviceInfo();},"Đang nhập "+file.name+"…");
};
$("drop").ondragover=e=>{e.preventDefault();$("drop").classList.add("hover");};
$("drop").ondragleave=()=>$("drop").classList.remove("hover");
$("drop").ondrop=e=>{
  e.preventDefault(); $("drop").classList.remove("hover");
  const f=e.dataTransfer.files[0];
  if(f) task(async()=>{await upload("apk",f);deviceInfo();},"Đang kiểm tra APK…");
};
$("execute").onclick=()=>task(()=>start(true),"Đang kiểm tra cấu hình…");
$("plan").onclick=()=>task(()=>start(false),"Đang khởi tạo phiên…");
$("pick").onclick=()=>task(()=>go("library"));
$("search").onclick=()=>task(listKnowledge);
$("query").onkeydown=e=>{if(e.key==="Enter") task(listKnowledge);};
$("use").onclick=()=>task(async()=>{
  if(!sources.size) throw Error("Chọn case hoặc bug đã nhập từ CSV.");
  setMode("regression"); await go("setup");
});
task(async()=>{
  await overview();
  const active=info.runs.find(r=>r.id===info.active);
  await selectProject(active?.project||project);
  if(active) await monitor(active.id);
});
