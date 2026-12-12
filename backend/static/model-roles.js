"use strict";

window.CoeusModelRoles = (() => {
  const $=id=>document.getElementById(id);
  let app,inspectionPath,inspectionEpoch=0,opener;
  const study=()=>!window.CoeusWorkspace.isExamMode();
  function option(value,text){const node=app.element("option",text);node.value=value;return node;}
  function field(label,node){const box=app.element("label",label);box.append(node);return box;}
  function checkKey(role){return `coeus.roleCheck.${role.role}.${role.revision}.${JSON.stringify(role.effective)}`;}
  async function load(){
    if(!study())return;
    const data=await app.api("/api/model-roles");
    if(!study())return;
    $("model-roles-status").textContent=data.notice;$("model-roles-list").replaceChildren();
    for(const role of data.roles){
      const card=app.element("section",undefined,"evidence-card"),title=app.element("h4",role.title);
      title.id=`role-heading-${role.role}`;title.tabIndex=-1;card.append(title);
      const form=app.element("form"),inherit=app.element("input"),provider=app.element("select"),model=app.element("input"),endpoint=app.element("input"),key=app.element("input");
      inherit.type="checkbox";inherit.checked=role.inherit;
      for(const value of ["openai","deepseek","anthropic","compatible"])provider.append(option(value,value==="compatible"?"Compatible / local":value));
      const target=role.connection||role.effective||{};provider.value=target.provider||"openai";model.value=target.model||"";endpoint.value=target.base_url||"";
      model.maxLength=200;endpoint.maxLength=2000;key.type="password";key.autocomplete="off";key.maxLength=4000;
      const update=()=>{provider.disabled=model.disabled=key.disabled=inherit.checked;endpoint.disabled=inherit.checked||provider.value!=="compatible";if(inherit.checked)key.value="";};
      inherit.addEventListener("change",update);provider.addEventListener("change",update);update();
      form.append(field(`Inherit main connection for ${role.title}`,inherit),field(`${role.title} provider`,provider),field(`${role.title} model ID`,model),field(`${role.title} base URL`,endpoint),field(`${role.title} API key (optional; saved in OS credential store)`,key));
      const submit=app.element("button",`Save ${role.title}`);submit.type="submit";form.append(submit);
      form.addEventListener("submit",event=>{event.preventDefault();app.run(async()=>{
        const connection=inherit.checked?null:{provider:provider.value,model:model.value.trim(),base_url:provider.value==="compatible"?endpoint.value.trim():""};
        await app.api(`/api/model-roles/${role.role}`,{method:"PUT",body:{inherit:inherit.checked,revision:role.revision,connection,api_key:inherit.checked?"":key.value.trim()}});
        key.value="";await load();$("model-roles-status").textContent=`${role.title} saved. Existing tasks keep their admitted routes; future work uses this setting.`;app.state.focusAfter=title.id;
      },"Saving task model settings…",{blocking:false});});card.append(form);
      let checked;try{checked=JSON.parse(localStorage.getItem(checkKey(role))||"null");}catch{/* Optional dated check. */}
      const status=app.element("p",checked?`Last checked: ${new Date(checked.at).toLocaleString()} · ${checked.ok?"succeeded":"failed"}. A past check does not guarantee current quota or quality.`:"Not checked on this device. Saving does not contact the model.","fine-print");
      card.append(status,app.button(`Check saved ${role.title} route`,async()=>{
        await app.saveConnection();let success=false;
        try{await app.api(`/api/model-roles/${role.role}/check`,{method:"POST"});success=true;status.textContent="Small JSON check succeeded. This does not establish teaching quality or document context capacity.";}
        finally{try{localStorage.setItem(checkKey(role),JSON.stringify({at:Date.now(),ok:success}));}catch{/* Optional check date. */}}
      },"secondary",{blocking:false}));
      card.append(app.element("p",`Saved role revision ${role.revision}. Compatible endpoints use only keys stored for that exact URL. Checking makes a small billable request.`,"fine-print"));$("model-roles-list").append(card);
    }
  }
  async function refreshContext(){
    if(!inspectionPath||!study())return;
    const token=++inspectionEpoch,path=inspectionPath,rows=await app.api(path);
    if(token!==inspectionEpoch||path!==inspectionPath||!study())return;
    const body=$("context-content");body.replaceChildren();
    if(!rows.length)body.append(app.element("p","No assembled requests are recorded yet. Refresh after preparation begins or send a teacher message."));
    for(const row of rows){
      const card=app.element("section",undefined,"evidence-card");
      card.append(app.element("h3",`${row.role} · ${row.provider} / ${row.model}`),app.element("p",`${row.stage} · ${new Date(row.created_at).toLocaleString()}${row.cached?" · reused checked output":""}`),app.element("p",`Role revision ${row.role_revision}; route revision ${row.route_revision}. ${row.inherited?"Inherited connection.":"Explicit role override."}`,"fine-print"),app.element("p",`Estimated input: ${row.estimated_input_tokens} tokens. Estimated output reserve: ${row.estimated_output_reserve} tokens.`),app.element("p",row.estimation,"fine-print"),app.element("p",row.scope,"muted"));
      if(row.history)card.append(app.element("p",`${row.history.message_ids.length} saved discussion messages included; ${row.history.omitted_older_messages} older saved messages outside this request. Saved summary version: ${row.history.summary_version}. The new question was included in full.`));
      if(row.lesson_section_indexes)card.append(app.element("p",`${row.lesson_section_indexes.length} accessible lesson sections included.`));
      if(row.private)card.append(app.element("p",`${row.source_count} source bundle(s). Source passages, private teaching and assessment answers are withheld.`));
      else for(const [index,source] of (row.source_spans||[]).entries())for(const page of source.pages)card.append(app.button(`Source ${index+1} · p. ${page}`,async()=>{$("context-dialog").close();app.state.actionOpener=opener?.isConnected?opener:$("show-jobs");await app.showSource({source_id:source.source_id,page,quote:""});},"citation"));
      body.append(card);
    }
  }
  async function inspect(path){
    if(!study())return;opener=app.state.actionOpener||document.activeElement;inspectionPath=path;
    $("context-content").replaceChildren(app.element("p","Loading saved request metadata…"));$("context-dialog").showModal();
    await refreshContext();app.state.focusAfter="context-title";
  }
  function taskInspector(job){return app.button("Inspect request context",()=>inspect(`/api/jobs/${job.id}/context`),"quiet");}
  function lessonTools(parent){const concept=app.state.concept;parent.append(app.button("Inspect teacher request context",()=>inspect(`/api/concepts/${concept}/request-context`),"quiet"));}
  function aggregateValue(){return {token_limit:$("aggregate-token-limit").value?Number($("aggregate-token-limit").value):null,spend_limit:$("aggregate-spend-limit").value?Number($("aggregate-spend-limit").value):null,currency:$("aggregate-currency").value.trim().toUpperCase()};}
  function renderAggregate(data){
    $("aggregate-token-limit").value=data.settings.token_limit??"";$("aggregate-spend-limit").value=data.settings.spend_limit??"";$("aggregate-currency").value=data.settings.currency;
    const period=data.period;$("aggregate-status").textContent=`${period.requests} request(s); ${period.input_tokens+period.output_tokens} reported tokens; ${period.unknown_usage_requests} unknown/in-flight. Estimated cost: ${period.estimated_cost===null?"unknown":period.estimated_cost} ${data.settings.currency}. ${data.notice}`;
    $("aggregate-records").replaceChildren();for(const row of data.records||[])$("aggregate-records").append(app.element("p",`${row.role||"Legacy / connection check"} · ${row.provider} / ${row.model} · ${row.status} · ${row.input_tokens??"unknown"} input / ${row.output_tokens??"unknown"} output · estimated ${row.cost??"unknown"} ${row.currency} · role revision ${row.role_revision}, route revision ${row.route_revision}`));
  }
  function close(){inspectionEpoch++;inspectionPath=null;$("context-dialog").close();$("context-content").replaceChildren();}
  function init(value){
    app=value;$("load-model-roles").addEventListener("click",()=>app.run(load,"Loading task model settings…",{blocking:false}));
    $("context-close").addEventListener("click",close);$("context-dialog").addEventListener("close",()=>{if(study())(opener?.isConnected?opener:$("show-jobs")).focus();});
    $("context-refresh").addEventListener("click",()=>app.run(refreshContext));
    $("aggregate-load").addEventListener("click",()=>app.run(async()=>renderAggregate(await app.api("/api/usage/all-roles")),"Loading shared usage…",{blocking:false}));
    $("aggregate-save").addEventListener("click",()=>app.run(async()=>renderAggregate(await app.api("/api/usage/all-roles",{method:"PUT",body:aggregateValue()})),"Saving shared limits…",{blocking:false}));
    $("aggregate-reset").addEventListener("click",()=>app.run(async()=>renderAggregate(await app.api("/api/usage/all-roles/reset",{method:"POST",body:aggregateValue()})),"Starting shared accounting period…",{blocking:false}));
  }
  return {init,load,inspect,taskInspector,lessonTools,close};
})();
