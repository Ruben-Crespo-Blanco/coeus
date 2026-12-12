"use strict";

// Expand the already-rendered visual, retaining controls, captions and citations.
window.CoeusReading = (() => {
  const $=id=>document.getElementById(id);
  let anchor, figure, opener, zoomButton, scroll;
  function close() {
    if(!figure)return;
    if (anchor.parentNode) anchor.parentNode.insertBefore(figure,anchor);
    else figure.remove(); // A background material refresh may have replaced its former parent.
    anchor.remove();zoomButton.hidden=false;
    figure=null; $("visual-dialog").close();
    opener?.focus({preventScroll:true});
    if(Number.isFinite(scroll))$("reading-scroll").scrollTop=scroll;
  }
  function expand(node,button) {
    if(window.CoeusWorkspace.isExamMode())return;
    figure=node;opener=button;zoomButton=button;scroll=$("reading-scroll").scrollTop;
    anchor=document.createElement("div");node.parentNode.insertBefore(anchor,node);
    button.hidden=true;$("visual-viewport").replaceChildren(node);$("visual-zoom").value="100";scale();
    $("visual-dialog").showModal();$("close-visual").focus();
  }
  function scale() {$("visual-viewport").style.setProperty("--visual-scale",String(Number($("visual-zoom").value)/100));}
  function control(node,button) {
    const action=button("Expand visual",()=>expand(node,action),"secondary");
    return action;
  }
  function init() {
    $("close-visual").addEventListener("click",close);
    $("visual-dialog").addEventListener("close",close);
    $("visual-zoom").addEventListener("input",scale);
  }
  return {init,control,close};
})();
