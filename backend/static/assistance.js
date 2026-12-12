"use strict";

window.CoeusAssistance = (() => {
  let app;
  const opened=new Set();
  const names=["Clarification","Hint 1 · attention","Hint 2 · premise","Hint 3 · next move","Worked explanation · solution revealed"];
  const path = id => `/api/concepts/${app.state.concept}/messages/${id}/assistance`;
  function tools(box,message) {
    if(message.role==="assistant" && message.content?.assistance){
      const record=message.content.assistance;
      box.prepend?.(app.element("p",names[record.level],"assistance-label"));
      box.append(app.element("p",record.solution_revealed?"A worked solution was requested. This is assisted learning, not evidence of unaided success.":"Help requested for a saved attempt. This does not change tests, mastery or recall.","fine-print"));
      box.append(app.button("Return to my attempt",()=>window.CoeusConversation.showMessage(record.attempt_message_id),"quiet"));
      return;
    }
    if(message.role!=="user" || message.status!=="answered")return;
    const panel=app.element("details",undefined,"assistance-tools"),body=app.element("div");
    panel.append(app.element("summary","Help with this attempt — optional"),body);box.append(panel);
    let saved=message.assistance||{revision:0,level:0,events:[]};
    const concept=app.state.concept,base=path(message.id);
    const disclosureKey=`${concept}.${message.id}`;panel.open=opened.has(disclosureKey);
    async function refresh(){
      if(window.CoeusWorkspace.isExamMode()||concept!==app.state.concept)return;
      saved=await app.api(base);draw();
    }
    async function request(level){
      const key=`coeus.hintRequest.${concept}.${message.id}.${saved.revision}.${level}`;
      let client;
      try{client=localStorage.getItem(key);}catch{/* Optional recovery key. */}
      client ||= crypto.randomUUID();try{localStorage.setItem(key,client);}catch{/* Backend request IDs remain authoritative. */}
      await window.CoeusRecovery.saveChat();
      await app.saveConnection();
      try{
        await app.api(base,{method:"POST",body:{client_id:client,revision:saved.revision,level}});
        try{localStorage.removeItem(key);}catch{/* Optional recovery key. */}
      }catch(error){await refresh().catch(()=>{});throw error;}
      await app.restoreConversation();
      await window.CoeusRecovery.loadJobs();
      app.state.focusAfter=`message-${message.id}`;
    }
    function draw(){
      body.replaceChildren(app.element("p",saved.solution_revealed?names[4]:saved.assisted?names[saved.level]:"No hint used on this attempt. Clarifications do not count as a hint rung.","assistance-label"));
      body.append(app.element("p","Help is voluntary and uses model access. Clarification restates the task; hints become more explicit only when you ask. A worked explanation reveals the solution. None of these actions changes your scores or unlocks.","fine-print"));
      if(saved.historical){body.append(app.element("p","Lesson evidence changed. These help records are historical; share a new reasoning attempt for current help."));return;}
      if(saved.pending){
        body.append(app.element("p","Your help request is saved. It will appear in the discussion after checking. If preparation stopped, resume the same request below.","muted"));
        body.append(app.button("Resume saved help",async()=>{await app.api(`${base}/${saved.pending}/resume`,{method:"POST"});await app.restoreConversation();await window.CoeusRecovery.loadJobs();},"secondary"));
      }else{
        body.append(app.button("Clarify the task",()=>request(0),"quiet"));
        if(!saved.solution_revealed){
          if(saved.level<3)body.append(app.button(saved.level?"More help":"Give me a hint",()=>request(saved.level+1)));
          body.append(app.button("Show worked explanation",()=>request(4),"secondary"));
        }
      }
      for(const event of saved.events||[]){
        if(!event.response_message_id)continue;
        body.append(app.button(`Read saved ${names[event.delivered_level].toLowerCase()}`,()=>window.CoeusConversation.showMessage(event.response_message_id),"quiet"));
      }
      body.append(app.element("p","Source checks and independent review reduce excessive hints, but cannot guarantee that wording never reveals too much.","fine-print"));
    }
    draw();panel.addEventListener("toggle",()=>{if(panel.open){opened.add(disclosureKey);app.run(refresh,"Loading saved help…",{blocking:false});}else opened.delete(disclosureKey);});
  }
  function init(value){app=value;}
  return {init,tools};
})();
