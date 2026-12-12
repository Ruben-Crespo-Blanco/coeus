"use strict";

// Explanations between accessible lessons never replace the prerequisite chain.
window.CoeusConnections = (() => {
  const $ = id => document.getElementById(id);
  let app, owner, data, epoch = 0, pending, client, selected = new Set();
  let view = {across:false, center:"", node:0, edge:0, hidden:false, zoom:1, focus:""};
  const studying = () => !window.CoeusWorkspace.isExamMode();
  const storageKey = () => `coeus.connections.${owner}`;
  function remember() {try {localStorage.setItem(storageKey(), JSON.stringify({...view, selected:[...selected], pending, client}));} catch { /* Optional local view state. */ }}
  function option(value, text) {const item=app.element("option",text);item.value=value;return item;}
  async function load() {
    if (!studying() || $("connections-panel").hidden) return;
    const token=++epoch, course=owner;
    const query=new URLSearchParams({across:view.across,center:view.center||"",node_offset:view.node,edge_offset:view.edge,hidden:view.hidden});
    const result=await app.api(`/api/courses/${course}/connections?${query}`);
    if (token!==epoch || owner!==course || !studying()) return;
    data=result;render();remember();
  }
  function control(label, action, options) {return app.button(label,action,"secondary",options);}
  function selectNode(id) {view.focus=id;remember();render();app.state.focusAfter="connection-node-detail";$("connection-node-detail").focus();}
  function svgElement(tag, attributes) {
    const node=document.createElementNS("http://www.w3.org/2000/svg",tag);
    for (const [key,value] of Object.entries(attributes)) node.setAttribute(key,String(value));
    return node;
  }
  function diagram(parent) {
    const nodes=new Map(data.nodes.map(n=>[n.id,n]));
    for(const edge of data.edges)for(const endpoint of [edge.left,edge.right])nodes.set(endpoint.id,endpoint);
    // Both API pages are bounded; endpoints of visible edges are included as labels.
    const list=[...nodes.values()], positions=new Map(list.map((n,i)=>[n.id,{x:20+(i%3)*240,y:30+Math.floor(i/3)*85}]));
    const height=Math.max(120,Math.ceil(list.length/3)*85+35);
    const scroll=app.element("div",undefined,"connections-map-scroll");
    const svg=svgElement("svg",{viewBox:`0 0 740 ${height}`,width:740*view.zoom,height:height*view.zoom,role:"group","aria-label":"Concept connections overview. Lesson buttons and the relationship list provide the same actions."});
    for(const edge of data.edges){const a=positions.get(edge.left.id),b=positions.get(edge.right.id);if(a&&b)svg.append(svgElement("line",{x1:a.x+105,y1:a.y+25,x2:b.x+105,y2:b.y+25,stroke:"currentColor","stroke-width":1,opacity:.35}));}
    for(const n of list){const p=positions.get(n.id),g=svgElement("g",{role:"button",tabindex:0,"aria-label":`Select ${n.course_title} / ${n.title}`,"aria-pressed":view.focus===n.id});
      g.addEventListener("click",()=>selectNode(n.id));g.addEventListener("keydown",event=>{if(["Enter"," "].includes(event.key)){event.preventDefault();selectNode(n.id);}});
      g.append(svgElement("rect",{x:p.x,y:p.y,width:210,height:52,rx:9,fill:"var(--surface)",stroke:"currentColor","stroke-width":view.focus===n.id?3:1}));
      const text=svgElement("text",{x:p.x+10,y:p.y+23,fill:"currentColor","font-size":14});text.textContent=n.title.length>26?n.title.slice(0,25)+"…":n.title;g.append(text);
      const title=svgElement("title",{});title.textContent=`${n.course_title}: ${n.title}`;g.append(title);svg.append(g);
    }
    scroll.append(svg);parent.append(scroll);
    const tools=app.element("div",undefined,"compact-actions");
    tools.append(control("Zoom out",()=>{view.zoom=Math.max(.5,view.zoom-.25);render();remember();}),control("Zoom in",()=>{view.zoom=Math.min(2,view.zoom+.25);render();remember();}),control("Reset map",()=>{view.zoom=1;view.focus="";render();remember();}));parent.append(tools);
  }
  function pager(parent, kind, total, size, next) {
    const controls=app.element("div",undefined,"compact-actions"), offset=view[kind];
    controls.append(app.element("span",`${kind==="node"?"Lessons":"Relationships"}: ${total ? offset+1:0}–${Math.min(total,offset+size)} of ${total}`));
    const previous=control(`Previous ${kind==="node"?"lessons":"relationships"}`,()=>{view[kind]=Math.max(0,offset-size);return load();});previous.disabled=offset===0;
    const following=control(`Next ${kind==="node"?"lessons":"relationships"}`,()=>{view[kind]=next;return load();});following.disabled=next===null;
    controls.append(previous,following);parent.append(controls);
  }
  async function build() {
    await app.saveConnection();
    client ||= crypto.randomUUID();
    const job=await app.api(`/api/courses/${owner}/connections`,{method:"POST",body:{node_ids:[...selected],client_id:client}});
    pending=job.id;remember();updateBuild();$("connections-status").textContent="Building checked connections. You can keep studying or close this view.";
    await poll();
  }
  async function poll() {
    if (!pending || !studying()) return;
    const course=owner,id=pending,job=await app.api(`/api/jobs/${pending}`);
    if(course!==owner || id!==pending || !studying())return;
    if (["succeeded","failed","blocked","cancelled","interrupted"].includes(job.status)) {
      pending=null;client=null;remember();
      if(!$("connections-panel").hidden)await load();
      $("connections-status").textContent=job.status==="succeeded"?"Connections checked and saved. Unsupported suggestions were omitted.":"Preparation needs attention. Saved connections remain available; use Generation tasks to recover the task.";
    }
  }
  function render() {
    const target=$("connections-content");target.replaceChildren();
    const filters=app.element("div",undefined,"compact-actions");
    const scope=app.element("select");scope.setAttribute("aria-label","Connection scope");scope.append(option("course","This course"),option("all","Accessible courses"));scope.value=view.across?"all":"course";
    scope.addEventListener("change",()=>app.run(()=>{view.across=scope.value==="all";view.node=0;view.edge=0;selected.clear();client=null;return load();}));
    const center=control(view.center?"Show all accessible concepts":"Focus on current lesson",()=>{view.center=view.center?"":app.state.concept||"";view.edge=0;return load();});center.disabled=!app.state.concept&&!view.center;
    const dismissed=control(view.hidden?"Show active connections":"Show dismissed connections",()=>{view.hidden=!view.hidden;view.edge=0;return load();});filters.append(scope,center,dismissed);target.append(filters);
    target.append(app.element("p","Explanatory links only. They are not course prerequisites, and lines do not indicate mastery. Direction and relation type appear in the list. Cycles are allowed.","fine-print"));
    diagram(target);
    const detail=app.element("p",undefined,"muted");detail.id="connection-node-detail";detail.tabIndex=-1;
    const focused=data.nodes.find(n=>n.id===view.focus)||data.edges.flatMap(e=>[e.left,e.right]).find(n=>n.id===view.focus);
    detail.textContent=focused?`Selected lesson: ${focused.course_title} / ${focused.title}. ${focused.mastered?"Previously passed.":"Accessible, not yet passed."}`:"Choose a lesson below to highlight it in the map.";target.append(detail);
    target.append(app.element("h3","Accessible lessons"),app.element("p","Select two to ten lessons to build connections. Changing scope does not generate anything. Selecting lessons from other courses explicitly includes their evidence.","fine-print"));
    for(const n of data.nodes){const row=app.element("div",undefined,"compact-actions"),label=app.element("label"),check=app.element("input");check.type="checkbox";check.checked=selected.has(n.id);check.setAttribute("aria-label",`Include ${n.course_title} / ${n.title}`);
      check.addEventListener("change",()=>{if(check.checked&&selected.size>=10){check.checked=false;$("connections-status").textContent="Choose at most ten lessons per batch.";return;}if(check.checked)selected.add(n.id);else selected.delete(n.id);client=null;remember();updateBuild();});
      label.append(check,document.createTextNode(`${n.course_title} / ${n.title}`));row.append(label,control(`Select ${n.title}`,()=>selectNode(n.id)),app.link("Open lesson",n.url),app.link("Practice lesson",`${n.url}#practice`));target.append(row);
    }
    pager(target,"node",data.node_count,50,data.next_node_offset);
    const buildButton=control("Build connections",build);buildButton.id="build-connections";target.append(buildButton);updateBuild();
    target.append(app.element("h3",view.hidden?"Dismissed relationships":"Saved relationships"));
    if(!data.edges.length)target.append(app.element("p","No current connections in this view. Select accessible lessons and build a checked batch, or change the filters.","muted"));
    for(const edge of data.edges){const card=app.element("article",undefined,"evidence-card");card.append(app.element("h4",`${edge.left.course_title} / ${edge.left.title} → ${edge.relation.kind} → ${edge.right.course_title} / ${edge.right.title}`));app.cited(card,edge.relation);
      card.append(app.element("p",edge.status,"fine-print"),app.element("p",edge.relation.uncertainty||"No specific uncertainty was recorded. This remains a model-generated suggestion.","muted"));
      card.append(app.link(`Open ${edge.left.title}`,edge.left.url),app.link(`Open ${edge.right.title}`,edge.right.url),control("Select related lesson",()=>selectNode(edge.right.id)));
      card.append(control("Add connection to notes",()=>window.CoeusCourseNotebook.insertQuotation(`${edge.left.title} ${edge.relation.kind} ${edge.right.title}\n${edge.relation.text}\n${edge.relation.citations.map(c=>`Source ${c.source_title||c.source_id}, p. ${c.page}: ${c.quote}`).join("\n")}\n[${edge.left.title}](${edge.left.url}) · [${edge.right.title}](${edge.right.url})`),{blocking:false}),control(view.hidden?"Restore connection":"Dismiss connection",async()=>{await app.api(`/api/connections/${edge.id}/visibility`,{method:"PUT",body:{hidden:!view.hidden}});await load();}),window.CoeusQuality.reportButton("connection",edge.id,edge.left.id));target.append(card);
    }
    pager(target,"edge",data.edge_count,100,data.next_edge_offset);
  }
  function updateBuild(){const button=$("build-connections");if(button){button.disabled=selected.size<2||!!pending;button.textContent=pending?"Building connections…":`Build connections (${selected.size} selected)`;}}
  async function open() {
    if(!studying()||!app.state.course)return;
    if(owner!==app.state.course.id){owner=app.state.course.id;selected=new Set();pending=null;client=null;view={across:false,center:"",node:0,edge:0,hidden:false,zoom:1,focus:""};
      try{const saved=JSON.parse(localStorage.getItem(storageKey())||"null");if(saved){view.across=!!saved.across;view.center=typeof saved.center==="string"?saved.center:"";view.focus=typeof saved.focus==="string"?saved.focus:"";view.hidden=!!saved.hidden;view.zoom=[.5,.75,1,1.25,1.5,1.75,2].includes(saved.zoom)?saved.zoom:1;pending=typeof saved.pending==="string"?saved.pending:null;client=typeof saved.client==="string"?saved.client:null;selected=new Set((saved.selected||[]).filter(s=>typeof s==="string").slice(0,10));}}catch{/* Ignore malformed optional view preferences. */}
    }
    $("connections-panel").hidden=false;await load();$("connections-title").focus();
  }
  function init(value){app=value;$("connections-button").addEventListener("click",()=>app.run(open));$("connections-close").addEventListener("click",()=>{$("connections-panel").hidden=true;epoch++;$("connections-button").focus();});setInterval(()=>{if(!app.state.busy)poll().catch(()=>{});},2500);}
  return {init,open};
})();
