"use strict";

// Open practice keeps immutable attempts and advisory help separate from scored tests.
window.CoeusPractice = (() => {
  const $=id=>document.getElementById(id);
  let app,owner,session,dirty=false,timer,saving=false,saveChain=Promise.resolve(),epoch=0;
  let drawing=null,undo=[],pointer=false,cursor={x:320,y:200},lineStart=null,requestId,nextOffset=null,history=[],signature;
  let drawingReady=Promise.resolve(),drawingEpoch=0;
  const study=()=>!window.CoeusWorkspace.isExamMode();
  const key=id=>`coeus.practiceDraft.${id}`;
  function notice(text){$("practice-save-status").textContent=text;}
  function work(){return {reasoning:$("practice-reasoning").value,code:$("practice-code").value,language:$("practice-language").value||"python",drawing,description:$("practice-description").value};}
  function remember(){if(!session)return;try{localStorage.setItem(key(session.id),JSON.stringify({revision:session.revision,work:work()}));}catch{/* Backend saving still works if browser storage is full. */}}
  function changed(){if(!study()||session?.state!=="active")return;dirty=true;remember();notice("Working retained on this device. Saving…");clearTimeout(timer);timer=setTimeout(()=>flush().catch(error=>notice(`${error.message} Your device draft is retained.`)),650);}
  function flush(){
    clearTimeout(timer);
    saveChain=saveChain.catch(()=>{}).then(async()=>{
      if(!dirty||!session||!study()||session.state!=="active")return;
      const id=session.id,revision=session.revision,snapshot=work();saving=true;
      try{
        const saved=await app.api(`/api/practice/${id}/draft`,{method:"PUT",body:{revision,work:snapshot}});
        if(session?.id!==id)return;
        session=saved;
        dirty=JSON.stringify(work())!==JSON.stringify(snapshot);
        if(drawing===snapshot.drawing)drawing=saved.draft.drawing;
        if(!dirty){try{localStorage.removeItem(key(id));}catch{/* Optional device recovery. */}}
        else remember();
        notice(dirty?"New edits remain to save.":"Practice working saved.");
      }finally{saving=false;}
    });return saveChain;
  }
  function option(value,text){const node=app.element("option",text);node.value=value;return node;}
  async function inventory(more=false){
    const course=owner,offset=more?nextOffset:0;
    const result=await app.api(`/api/concepts/${owner}/practice?offset=${offset||0}`);
    if(course!==owner||!study())return;
    history=more?[...history,...result.sessions]:result.sessions;nextOffset=result.next_offset;
    $("practice-sessions").replaceChildren(option("","Choose a saved session"));
    for(const item of history)$("practice-sessions").append(option(item.id,`${item.kind} · ${item.state} · ${new Date(item.created_at).toLocaleString()}`));
    if(session)$("practice-sessions").value=session.id;
    $("practice-more").hidden=nextOffset===null;
  }
  function editor(value){
    for(const [field,name] of [["reasoning","reasoning"],["code","code"],["language","language"],["description","description"]])$("practice-"+field).value=value[name]||"";
    drawing=value.drawing||null;undo=[];redraw();
  }
  async function choose(id){
    await flush();const token=++epoch,concept=owner;
    const value=await app.api(`/api/practice/${encodeURIComponent(id)}`);
    if(token!==epoch||concept!==owner||!study())return;
    if(value.concept_id!==owner)throw new Error("Choose practice belonging to this lesson.");
    session=value;signature=null;dirty=false;editor(value.draft);$("practice-restore-device").hidden=true;
    try{
      localStorage.setItem(`coeus.practiceSession.${owner}`,id);
      const draft=JSON.parse(localStorage.getItem(key(id))||"null");
      if(draft&&JSON.stringify(draft.work)!==JSON.stringify(value.draft)){
        if(draft.revision===value.revision&&value.state==="active"){editor(draft.work);dirty=true;notice("Unsent device draft restored. Save to keep it in your learning profile.");}
        else{$("practice-restore-device").hidden=false;notice("A different device draft is retained. Restore it deliberately or keep the saved working.");}
      }else notice("Saved practice working loaded.");
    }catch{/* Profile data remains available without device storage. */}
    $("practice-kind").value=session.kind;$("practice-sessions").value=session.id;render();
  }
  function pending(){return session&&(session.state==="preparing"||session.submissions.some(s=>s.state==="preparing"||s.help.some(h=>h.state==="preparing")));}
  async function refresh(){
    if(!study()||!session||saving||$("practice-panel").hidden)return;
    const id=session.id,concept=owner,value=await app.api(`/api/practice/${session.id}`);
    if(id!==session?.id||concept!==owner||!study())return;
    // Polling updates feedback, not the editor or unsaved working.
    session=value;render();
  }
  async function newProblem(){
    await flush();await app.saveConnection();requestId ||= crypto.randomUUID();
    const result=await app.api(`/api/concepts/${owner}/practice`,{method:"POST",body:{kind:$("practice-kind").value,client_id:requestId}});
    requestId=null;await inventory();await choose(result.id);await window.CoeusRecovery.loadJobs();
  }
  async function action(name){
    await flush();if(name==="prepare"||name==="resume")await app.saveConnection();
    const value=await app.api(`/api/practice/${session.id}/${name}`,{method:"POST",body:{revision:session.revision}});
    session=value;signature=null;render();await inventory();
  }
  async function submit(){
    await flush();await app.saveConnection();
    const storage=`coeus.practiceSubmit.${session.id}.${session.revision}`;
    let client;try{client=localStorage.getItem(storage);}catch{/* Optional lost-response recovery. */}
    client ||= crypto.randomUUID();try{localStorage.setItem(storage,client);}catch{/* Backend still persists submitted work. */}
    session=await app.api(`/api/practice/${session.id}/submissions`,{method:"POST",body:{revision:session.revision,client_id:client}});
    try{localStorage.removeItem(storage);}catch{/* Optional recovery key. */}
    signature=null;render();await window.CoeusRecovery.loadJobs();
  }
  async function hint(submission,level){
    await flush();await app.saveConnection();
    const storage=`coeus.practiceHint.${submission.id}.${submission.help.length}.${level}`;
    let client;try{client=localStorage.getItem(storage);}catch{/* Optional recovery key. */}
    client ||= crypto.randomUUID();try{localStorage.setItem(storage,client);}catch{/* Backend request IDs remain authoritative. */}
    session=await app.api(`/api/practice/${session.id}/submissions/${submission.id}/help`,{method:"POST",body:{revision:submission.help.length,level,client_id:client}});
    try{localStorage.removeItem(storage);}catch{/* Optional recovery key. */}
    signature=null;render();await window.CoeusRecovery.loadJobs();
  }
  async function recover(url){await app.saveConnection();await app.api(url,{method:"POST"});await refresh();await window.CoeusRecovery.loadJobs();}
  function render(){
    const current=JSON.stringify([session?.id,session?.state,session?.revision,session?.historical,session?.solution_revealed,session?.submissions]);
    if(signature===current)return;signature=current;
    const problem=$("practice-problem"),results=$("practice-results"),actions=$("practice-actions");problem.replaceChildren();results.replaceChildren();actions.replaceChildren();
    $("practice-editor").hidden=!session?.problem;
    $("practice-status").textContent=session?`${session.kind} practice · ${session.state}. ${session.authority}`:"Choose a saved session or explicitly prepare a new problem. Opening practice does not generate anything.";
    if(!session)return;
    $("practice-code-fields").hidden=session.kind!=="code";$("practice-drawing-fields").hidden=session.kind!=="drawing";
    $("practice-editor").inert=session.state!=="active"||session.historical;
    if(session.historical)problem.append(app.element("p","This problem uses older lesson evidence. Your history is retained; start a new problem to continue using current sources.","warning"));
    if(session.problem)app.cited(problem,session.problem);
    if(session.state==="preparing")actions.append(app.button("Resume saved preparation",()=>action("prepare")));
    if(session.state==="stopped")actions.append(app.button("Resume practice",()=>action("resume")));
    else if(session.state!=="concluded")actions.append(app.button("Stop practice",()=>action("stop"),"quiet"));
    if(session.state==="active"&&!session.historical)actions.append(app.button("Finish and view solution",()=>action("conclude"),"secondary"));
    if(session.solution){const box=app.element("section",undefined,"evidence-card");box.append(app.element("h3","Committed worked solution — revealed"));app.cited(box,session.solution);for(const item of session.rubric||[])box.append(app.element("p",item));results.append(box);}
    for(const submission of session.submissions){
      const box=app.element("section",undefined,"evidence-card");box.id=`practice-submission-${submission.id}`;box.tabIndex=-1;
      box.append(app.element("h3",`Your attempt ${submission.revision} · ${submission.assisted?"assisted / solution known":"no hint recorded"}`));
      const working=app.element("details");working.append(app.element("summary","Read saved working"),app.element("p",submission.work.reasoning));
      if(submission.work.code){const pre=app.element("pre",submission.work.code);working.append(app.element("p",`${submission.work.language} · Code not run`,"fine-print"),pre);}
      if(submission.work.description)working.append(app.element("p",submission.work.description));
      if(submission.work.drawing){const image=app.element("img");image.src=`data:image/png;base64,${submission.work.drawing}`;image.alt=submission.work.description||"Saved practice drawing";working.append(image);}box.append(working);
      if(session.kind==="code")box.append(app.element("p","Code not run. Feedback is an advisory reading of your code.","warning"));
      if(session.kind==="drawing")box.append(app.element("p","Image retained privately. Review uses your description; the model has not inspected this image.","fine-print"));
      if(submission.feedback){
        box.append(app.element("h4",`Advisory feedback · ${submission.feedback.outcome.replaceAll("_"," ")}`));app.cited(box,submission.feedback);
        for(const text of submission.feedback.strengths)box.append(app.element("p",`Supported: ${text}`));for(const text of submission.feedback.gaps)box.append(app.element("p",`Consider: ${text}`));
        const waiting=submission.help.find(h=>h.state==="preparing"),level=Math.max(0,...submission.help.filter(h=>h.state==="complete").map(h=>h.requested_level));
        if(session.state==="active"&&!session.historical){
          if(waiting)box.append(app.element("p","Your help request is saved. Resume the same request if preparation stopped."),app.button("Resume practice help",()=>recover(`/api/practice/${session.id}/submissions/${submission.id}/help/${waiting.id}/resume`)));
          else{box.append(app.button("Clarify this practice task",()=>hint(submission,0),"quiet"));if(!session.solution_revealed){if(level<3)box.append(app.button(level?"More practice help":"Hint for this attempt",()=>hint(submission,level+1)));box.append(app.button("Show practice worked explanation",()=>hint(submission,4)));}}
        }
      }else{box.append(app.element("p","Working saved; feedback is being prepared. You can revise your draft while it runs.","muted"));if(session.state==="active")box.append(app.button("Resume advisory feedback",()=>recover(`/api/practice/${session.id}/submissions/${submission.id}/resume`)));}
      for(const help of submission.help){if(!help.response)continue;const card=app.element("div",undefined,"lesson-section");card.append(app.element("h4",help.requested_level===4?"Worked explanation — solution revealed":help.requested_level===0?"Clarification":`Hint ${help.requested_level}`));app.cited(card,help.response);box.append(card);}
      results.append(box);
    }
  }
  function redraw(){
    if(!session||session.kind!=="drawing")return;
    const token=++drawingEpoch,canvas=$("practice-canvas"),context=canvas.getContext("2d");context.fillStyle="white";context.fillRect(0,0,640,400);context.strokeStyle="#25382f";context.lineWidth=3;
    canvas.dataset.ready=drawing?"false":"true";canvas.setAttribute("aria-busy",String(!!drawing));
    drawingReady=drawing?new Promise(resolve=>{
      const image=new Image();
      image.onload=()=>{
        if(token===drawingEpoch){const scale=Math.min(640/image.width,400/image.height),width=image.width*scale,height=image.height*scale;context.drawImage(image,(640-width)/2,(400-height)/2,width,height);canvas.dataset.ready="true";canvas.setAttribute("aria-busy","false");}
        resolve();
      };
      image.onerror=()=>{if(token===drawingEpoch){canvas.setAttribute("aria-busy","false");notice("Drawing preview could not load. Save to validate the retained image, or restore a previous drawing.");}resolve();};
      image.src=`data:image/png;base64,${drawing}`;
    }):Promise.resolve();
    $("practice-drawing-undo").disabled=!undo.length;
  }
  function checkpoint(){undo.push(drawing);if(undo.length>15)undo.shift();$("practice-drawing-undo").disabled=false;}
  function capture(){drawing=$("practice-canvas").toDataURL("image/png").split(",")[1];changed();}
  async function line(a,b){
    const id=session?.id,end={...b};
    // Undo/restore decodes asynchronously. Apply a new stroke only after the latest
    // restored raster is visible, rather than capturing the temporary blank canvas.
    while(true){const ready=drawingReady;await ready;if(ready===drawingReady)break;}
    if(session?.id!==id||session?.state!=="active"||!study()||$("practice-canvas").dataset.ready!=="true")return;
    checkpoint();const context=$("practice-canvas").getContext("2d");context.beginPath();context.moveTo(a.x,a.y);context.lineTo(end.x,end.y);context.stroke();capture();
  }
  async function upload(){
    const file=$("practice-upload").files?.[0];if(!file)return;
    if(!["image/png","image/jpeg"].includes(file.type)||file.size>2*1024*1024)throw new Error("Choose a PNG/JPEG drawing up to 2 MB.");
    const value=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(",")[1]);reader.onerror=()=>reject(new Error("Could not read the selected drawing."));reader.readAsDataURL(file);});
    checkpoint();drawing=value;dirty=true;remember();await flush();redraw();$("practice-upload").value="";
  }
  async function open(){
    if(!app.state.concept||!study())return;
    if(owner!==app.state.concept){await flush();owner=app.state.concept;session=null;dirty=false;signature=null;}
    $("practice-panel").hidden=false;await inventory();
    if(!session){let id;try{id=localStorage.getItem(`coeus.practiceSession.${owner}`);}catch{/* Optional saved selection. */}id ||= history[0]?.id;if(id){try{await choose(id);}catch(error){if(error.status!==404)throw error;}}}
    render();app.state.focusAfter="practice-title";
  }
  function lessonTools(parent){parent.append(app.button("Open practice — no mastery",open,"secondary"));}
  function init(value){
    app=value;
    for(const field of ["reasoning","code","language","description"])$("practice-"+field).addEventListener("input",changed);
    $("practice-kind").addEventListener("change",()=>{requestId=null;});
    $("practice-new").addEventListener("click",()=>app.run(newProblem));
    $("practice-save").addEventListener("click",()=>app.run(flush));
    $("practice-submit").addEventListener("click",()=>app.run(submit));
    $("practice-sessions").addEventListener("change",()=>{if($("practice-sessions").value)app.run(()=>choose($("practice-sessions").value));});
    $("practice-more").addEventListener("click",()=>app.run(()=>inventory(true)));
    $("practice-close").addEventListener("click",()=>app.run(async()=>{await flush();$("practice-panel").hidden=true;app.state.focusAfter="lesson-title";}));
    $("practice-restore-device").addEventListener("click",()=>{try{const draft=JSON.parse(localStorage.getItem(key(session.id)));if(draft&&session.state==="active"){editor(draft.work);changed();$("practice-restore-device").hidden=true;}}catch{notice("The device draft could not be restored.");}});
    $("practice-add-line").addEventListener("click",()=>{const value=(id,max)=>Math.max(0,Math.min(max,Number($(id).value)||0));line({x:value("practice-x1",640),y:value("practice-y1",400)},{x:value("practice-x2",640),y:value("practice-y2",400)});});
    $("practice-drawing-undo").addEventListener("click",()=>{if(undo.length){drawing=undo.pop();redraw();changed();}});
    $("practice-drawing-clear").addEventListener("click",()=>{checkpoint();drawing=null;redraw();changed();});
    $("practice-upload").addEventListener("change",()=>app.run(upload));
    const canvas=$("practice-canvas"),point=event=>{const box=canvas.getBoundingClientRect();return {x:(event.clientX-box.left)*640/box.width,y:(event.clientY-box.top)*400/box.height};};
    canvas.addEventListener("pointerdown",event=>{if(session?.state!=="active"||!study())return;if(canvas.dataset.ready!=="true"){notice("Wait for the saved drawing to finish loading before adding a stroke.");return;}checkpoint();pointer=true;canvas.setPointerCapture(event.pointerId);const context=canvas.getContext("2d"),p=point(event);context.beginPath();context.moveTo(p.x,p.y);});
    canvas.addEventListener("pointermove",event=>{if(pointer){const p=point(event),context=canvas.getContext("2d");context.lineTo(p.x,p.y);context.stroke();}});
    const finish=()=>{if(pointer){pointer=false;capture();}};canvas.addEventListener("pointerup",finish);canvas.addEventListener("pointercancel",finish);
    canvas.addEventListener("keydown",event=>{if(!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"," "].includes(event.key))return;event.preventDefault();if(event.key===" "){if(lineStart){line(lineStart,cursor);lineStart=null;}else lineStart={...cursor};}else{cursor.x=Math.max(0,Math.min(640,cursor.x+(event.key==="ArrowLeft"?-10:event.key==="ArrowRight"?10:0)));cursor.y=Math.max(0,Math.min(400,cursor.y+(event.key==="ArrowUp"?-10:event.key==="ArrowDown"?10:0)));}$("practice-cursor").textContent=`Cursor ${cursor.x}, ${cursor.y}. ${lineStart?"Space finishes the line.":"Space marks a line start."}`;});
    setInterval(()=>{if(!app.state.busy&&pending())refresh().catch(error=>{$("practice-status").textContent=`Saved practice is retained. ${error.message}`;});},2500);
  }
  return {init,open,lessonTools,flush,refresh};
})();
