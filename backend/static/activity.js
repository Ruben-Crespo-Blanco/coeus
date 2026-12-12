"use strict";

window.CoeusActivity = (() => {
  const $=id=>document.getElementById(id);
  let app, notices=[];
  const seen=new Set();
  try {const saved=JSON.parse(localStorage.getItem("coeus.activity") || "{}");notices=Array.isArray(saved.notices)?saved.notices.slice(-30):[];for(const id of saved.seen || [])seen.add(id);} catch { /* Optional local inbox. */ }
  function render() {
    $("activity-button").textContent=`Activity${notices.length ? ` (${notices.length})` : ""}`;
    $("activity-list").replaceChildren();
    if(!notices.length)$("activity-list").append(app.element("p","No new activity."));
    for(const notice of [...notices].reverse()) {
      const card=app.element("div",undefined,"evidence-card");
      card.append(app.element("p",notice.text),app.button("Open relevant task",()=>window.CoeusRecovery.reveal(notice.id),"secondary"),app.button("Dismiss notice",()=>{
        notices=notices.filter(n=>n.key!==notice.key);persist();render();
      },"quiet"));$("activity-list").append(card);
    }
  }
  function persist(){try{localStorage.setItem("coeus.activity",JSON.stringify({notices,seen:[...seen].slice(-300)}));}catch{/* Session still works. */}}
  function observe(job) {
    if(!["succeeded","failed","blocked","interrupted","cancelled"].includes(job.status))return;
    const key=`${job.id}:${job.status}:${job.updated_at || ""}`;
    if(seen.has(key))return;
    seen.add(key);
    const name=({practice_problem:"Practice problem",practice_feedback:"Practice feedback",practice_hint:"Practice help",hint:"Requested help",connections:"Concept connections",diagnostic:"Starting-point diagnostic",course:"Course",lesson:"Lesson",lesson_prefetch:"Material prepared ahead",exam:"Test",tutor:"Teacher reply",visuals:"Visual aid",review:"Source review",quality:"Question check",evaluation:"Learning evaluation"})[job.kind] || "Task";
    const text=job.status==="succeeded"?`${name} is ready.`:job.status==="cancelled"?`${name} stopped. Saved stages remain available.`:`${name} needs attention. Completed stages are saved; open the task to continue.`;
    notices.push({key,id:job.id,text});notices=notices.slice(-30);persist();render();
  }
  function init(value){app=value;render();$("activity-button").addEventListener("click",()=>{if(!window.CoeusWorkspace.isExamMode()){$("activity-panel").hidden=!$("activity-panel").hidden;}});$("activity-close").addEventListener("click",()=>{$("activity-panel").hidden=true;$("activity-button").focus();});}
  return {init,observe};
})();
