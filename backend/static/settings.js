"use strict";

window.CoeusSettings = (() => {
  const $=id=>document.getElementById(id);
  let app;
  const identity=()=>[$("provider").value,$("model").value,$("custom-model").value,$("base-url").value].join("|");
  function checked(success) {
    try {localStorage.setItem(`coeus.connectionCheck.${identity()}`,JSON.stringify({at:Date.now(),success}));} catch {/* Optional dated indication. */}
    update();
  }
  function update() {
    if(!app)return;
    const model=$("model").value==="__custom__"?$("custom-model").value:$("model").value;
    $("connection-summary").textContent=`${$("provider").value || "Choose provider"} · ${model || "Choose model"}`;
    $("settings-connection-summary").textContent=$("connection-summary").textContent;
    $("connection-save-state").textContent=$("api-key").value || app.state.connectionDirty ? "Unsaved connection changes" : "Connection settings saved locally";
    let check;try {check=JSON.parse(localStorage.getItem(`coeus.connectionCheck.${identity()}`)||"null");}catch{/* Ignore damaged local state. */}
    $("connection-check-state").textContent=check?`Last checked: ${new Date(check.at).toLocaleString()} · ${check.success?"succeeded":"failed"}. This is a past result, not a current quota or quality guarantee.`:"Not checked on this device. Saving settings does not test the connection.";
  }
  function show(name) {
    $("settings-aggregate").hidden=name!=="usage";
    for(const key of ["connection","appearance","usage","local"]) {
      $("settings-"+key).hidden=key!==name;
      $("settings-show-"+key).setAttribute("aria-pressed",String(key===name));
    }
  }
  function init(value) {
    app=value;
    for(const key of ["connection","appearance","usage","local"])$("settings-show-"+key).addEventListener("click",()=>show(key));
    for(const id of ["api-key","model","custom-model","base-url"])$(id).addEventListener("input",()=>{
      app.state.connectionDirty=true;
      if(id === "api-key") {
        try {localStorage.removeItem(`coeus.connectionCheck.${identity()}`);} catch { /* No secret or check data is retained. */ }
      }
      update();
    });
    $("settings-backups").addEventListener("click",()=>{$("settings-dialog").close();$("open-library-tools").click();});
    show("connection"); update();
  }
  return {init,update,checked,show};
})();
