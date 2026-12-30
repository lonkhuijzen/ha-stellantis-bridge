class StellantisVehicleCard extends HTMLElement {
  constructor(){super();this.attachShadow({mode:"open"});this.open="";this.busy=false;}
  setConfig(c){if(!c.device)throw Error("Select a Stellantis vehicle");this.config=c;this._trackedIds=null;this.render();}
  set hass(h){
    const previous=this._hass;this._hass=h;
    if(!this.config)return;
    const registryChanged=!previous||previous.entities!==h.entities||previous.devices!==h.devices||this._trackedDevice!==this.config.device;
    if(registryChanged||!this._trackedIds){
      this._trackedDevice=this.config.device;
      this._trackedIds=Object.values(h.entities||{}).filter(e=>e.platform==="stellantis_bridge"&&e.device_id===this.config.device).map(e=>e.entity_id);
    }
    if(registryChanged||previous.language!==h.language||previous.locale!==h.locale||this._trackedIds.some(id=>previous.states[id]!==h.states[id]))this.render(true);
  }
  getCardSize(){return 7;}
  static getConfigElement(){return document.createElement("stellantis-vehicle-card-editor");}
  static getStubConfig(h){return {device:Object.values(h.entities||{}).find(e=>e.platform==="stellantis_bridge")?.device_id||""};}
  entity(key,domain="sensor"){const h=this._hass;return Object.values(h.entities||{}).find(e=>e.device_id===this.config.device&&e.platform==="stellantis_bridge"&&e.entity_id.startsWith(domain+".")&&(e.translation_key===key||e.unique_id?.endsWith("_"+key)||e.entity_id.endsWith("_"+key)))?.entity_id;}
  state(k,d){return this._hass.states[this.entity(k,d)];}
  esc(v){return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
  value(k,d){const s=this.state(k,d);return s?'<span class="info" role="button" tabindex="0" data-info="'+this.esc(s.entity_id)+'">'+this.esc(this._hass.formatEntityState(s))+'</span>':"—";}
  icon(i){return '<ha-icon icon="mdi:'+i+'"></ha-icon>';}
  async call(domain,service,data){if(this.busy)return;this.busy=true;this.refreshing=domain==="button"&&service==="press"&&data.entity_id===this.entity("wake_up","button");this.error="";if(this.refreshing)this.render(true);try{await this._hass.callService(domain,service,data);this.editing=false;}catch(e){this.error=e.message||String(e);}finally{this.busy=false;this.refreshing=false;this.render();}}
  render(preserve=false){if(!this.config||!this._hass)return;const h=this._hass,c=this.config,nl=(h.language||"").startsWith("nl"),t=(a,b)=>nl?a:b;
    const name=c.name||h.devices?.[c.device]?.name_by_user||h.devices?.[c.device]?.name||"Stellantis";
    const image=this.state("vehicle","image"),charging=this.state("charging","switch"),climate=this.state("climate_control","switch"),schedule=this.state("climate_control_schedule"),lock=this.state("doors","lock"),loc=this.state("location","device_tracker");
    const bar=(k,r,i,color)=>{let s=this.state(k);if(!s)return "";const n=Number(s.state),valid=!["unknown","unavailable",""].includes(s.state)&&Number.isFinite(n),p=valid?Math.max(0,Math.min(100,n)):0;let speed="";if(k==="high_voltage_battery_state_of_charge"){const active=this.state("charging_status")?.state==="InProgress";i=active?"battery-charging":"battery";const rate=this.state("charging_speed");if(active&&rate&&!["unknown","unavailable"].includes(rate.state))speed='<small class="charge-speed">'+this.value("charging_speed")+'</small>';}return '<div class="line">'+this.icon(i)+' <b>'+this.value(k)+'</b>'+speed+'<span>'+this.value(r)+'</span></div><div class="track"><div style="width:'+p+'%;background:'+color+'"></div></div>';};
    const tile=(key,icon,label,value)=>'<button class="tile'+((icon==="power-plug"&&this.state("charging_status")?.state==="InProgress")||(icon==="fan"&&climate?.state==="on")?" active":"")+'" data-open="'+key+'">'+this.icon(icon)+'<b>'+label+'</b><small>'+value+'</small></button>';
    const action=(key,domain,service,label,icon)=>{let id=this.entity(key,domain);const pending=key==="wake_up"&&this.refreshing;return id?'<button '+(pending?'class="refreshing" aria-busy="true" ':'')+'data-action="'+domain+':'+service+':'+id+'" '+(pending||!h.states[id]||(h.states[id].state==="unavailable"||(domain!=="button"&&h.states[id].state==="unknown"))?"disabled":"")+'>'+this.icon(icon)+(label?'<small>'+label+'</small>':"")+'</button>':"";};
    const toggle=(key,s)=>action(key,"switch",s.state==="on"?"turn_off":"turn_on",s.state==="on"?t("Uitschakelen","Turn off"):t("Inschakelen","Turn on"),"power");
    let programs=Array.isArray(schedule?.attributes.programs)?schedule.attributes.programs:[];
    const days=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"],labels=nl?["Ma","Di","Wo","Do","Vr","Za","Zo"]:days;
    let panel="";
    if(this.open==="climate"&&climate)panel='<section>'+toggle("climate_control",climate)+'</section>';if(this.open==="climate_schedule"){panel='<section><b>'+t("Klimaatregelingsschema’s","Climate schedules")+'</b>'+(programs.length?'<form id="schedule">'+programs.map((p,i)=>'<fieldset data-slot="'+Number(p.slot)+'"><legend>'+t("Programma","Program")+' '+Number(p.slot)+'</legend><div class="program-header"><label><input type="checkbox" class="enabled" '+(p.enabled?"checked":"")+'> '+t("Actief","Enabled")+'</label><input class="start" type="time" required value="'+this.esc(p.start)+'"><button type="submit" data-slot="'+Number(p.slot)+'">'+t("Opslaan","Save")+'</button></div><div class="days">'+days.map((d,j)=>'<label><input type="checkbox" value="'+d+'" '+(p.days||[]).includes(d).toString().replace("true","checked").replace("false","")+'>'+labels[j]+'</label>').join("")+'</div></fieldset>').join("")+'</form>':"")+'</section>';}
    if(this.open==="charging"&&charging)panel='<section>'+toggle("charging",charging)+'</section>';if(this.open==="charge_schedule"&&charging){panel='<section><b>'+t("Laadschema","Charging schedule")+'</b>'+'<form id="charge"><label>'+t("Uitgestelde start","Delayed start")+' <input type="time" required value="'+this.esc(charging.attributes.delayed_charging_start||"")+'"></label><button type="submit">'+t("Opslaan","Save")+'</button></form></section>'+panel;}
    const rows=[["odometer",t("Kilometerstand","Odometer")],["outside_temperature",t("Buitentemperatuur","Outside temperature")],["high_voltage_battery_temperature",t("Accutemperatuur","Battery temperature")],["high_voltage_battery_residual_energy",t("Resterende energie","Remaining energy")],["days_to_service",t("Onderhoud","Service")],["distance_to_service",t("Afstand tot onderhoud","Distance to service")]];
    const template=document.createElement("template");template.innerHTML='<style>:host{display:block}ha-card{padding:16px;color:var(--primary-text-color)}header,.line,.row{display:flex;align-items:center;gap:8px;justify-content:space-between}h2{margin:0;font-size:22px}small{color:var(--secondary-text-color)}.hero{width:100%;height:160px;object-fit:contain;transform:scale(1.5);pointer-events:none}.track{height:7px;background:var(--divider-color);border-radius:8px;overflow:hidden;margin:6px 0 14px}.track div{height:100%;border-radius:8px}.line > span:not(.info){margin-left:auto}.line > .info{margin-left:0}.charge-speed{white-space:nowrap}.tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}button{font:inherit;color:inherit;background:var(--secondary-background-color);border:1px solid var(--divider-color);border-radius:12px;padding:10px;cursor:pointer}button:disabled{opacity:.45;cursor:default}.tile.active{background:rgba(46,160,90,.18);border-color:var(--success-color,#39936b)}.tile.active ha-icon,.tile.active b{color:var(--success-color,#39936b)}.tile{display:grid;grid-template-columns:24px minmax(0,1fr);align-items:center;gap:5px 8px;text-align:left}.tile b{text-align:right;justify-self:end}.tile small{grid-column:1 / -1;text-align:right;justify-self:end}.actions{display:flex;flex-wrap:nowrap;gap:8px;margin-top:12px}.actions button{flex:1;min-width:0;padding:8px 4px;display:grid;justify-items:center;align-content:start;grid-template-rows:24px auto;gap:4px;min-height:76px}.actions small{text-align:center;line-height:1.15;font-size:11px}.row{padding:7px 0}.row small,.row b{font-size:inherit}section{margin:10px 0;padding:10px;border:1px solid var(--divider-color);border-radius:12px}fieldset{border:1px solid var(--divider-color);border-radius:8px;margin:10px 0;padding:10px}.program-header{display:flex;align-items:center;justify-content:space-between;gap:6px}.program-header input[type=time]{margin:0;min-width:0}.program-header button{margin-left:auto;flex-shrink:0}.days{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}.days label{display:grid;justify-items:center}input{color:inherit;background:var(--card-background-color);font:inherit}#charge{display:flex;align-items:center;justify-content:space-between;gap:8px}#charge button{margin-left:auto;flex-shrink:0}input[type=time]{margin:8px;border:1px solid var(--divider-color);border-radius:12px;padding:8px 10px}a{color:var(--primary-color)}.refreshing ha-icon{animation:stellantis-spin 1s linear infinite}@keyframes stellantis-spin{to{transform:rotate(360deg)}}.info{cursor:pointer}.error{color:var(--error-color)}.map{height:180px;margin:12px 0;overflow:hidden;border-radius:12px}</style><ha-card><header><div><h2>'+this.esc(name)+'</h2><small>'+this.value("motorization")+'</small></div>'+action("wake_up","button","press","","refresh")+'</header>'+(image?.attributes.entity_picture?'<img class="hero" src="'+this.esc(image.attributes.entity_picture)+'">':"")+bar("high_voltage_battery_state_of_charge","electric_range","battery-charging","#39936b")+bar("fuel_level","fuel_range","fuel","#528ac4")+'<div class="tiles">'+(charging?tile("charging","power-plug",t("Laden","Charging"),this.value("charging_status")):"")+(climate?tile("climate","fan",t("Klimaatregeling","Climate control"),this.value("climate_control_status")):"")+'</div>'+(!["charge_schedule","climate_schedule"].includes(this.open)?panel:"")+(loc?'<div class="map" id="map"></div>':"")+rows.filter(([k])=>this.state(k)).map(([k,l])=>'<div class="row"><small>'+l+'</small><b>'+this.value(k)+'</b></div>').join("")+'<div class="actions">'+(lock?action("doors","lock",lock.state==="locked"?"unlock":"lock",t("Slot","Lock"),lock.state==="locked"?"lock":"lock-open"):"")+action("lights","button","press",t("Lichten","Lights"),"car-light-high")+action("horn","button","press",t("Claxon","Horn"),"bullhorn")+(charging?'<button data-open="charge_schedule">'+this.icon("calendar-clock")+'<small>'+t("Laad<br>schema","Charging<br>schedule")+'</small></button>':"")+(schedule?'<button data-open="climate_schedule">'+this.icon("calendar-clock-outline")+'<small>'+t("Klimaat<br>schema","Climate<br>schedule")+'</small></button>':"")+'</div>'+(["charge_schedule","climate_schedule"].includes(this.open)?panel:"")+(this.error?'<p class="error">'+this.esc(this.error)+'</p>':"")+'</ha-card>';
    this.reconcile(this.shadowRoot,template.content,preserve);
    if(loc){const m=this.shadowRoot.getElementById("map");m.style.height="auto";const id=loc.entity_id;if(this.mapEntity!==id){this.mapEntity=id;this.mapCard=null;const token=this.mapToken={};window.loadCardHelpers().then(helpers=>{if(this.mapToken!==token)return;const card=helpers.createCardElement({type:"map",entities:[{entity:id,icon:"mdi:car",label_mode:"icon"}],default_zoom:15,aspect_ratio:"16:9",hours_to_show:0});this.mapCard=card;card.hass=this._hass;this.shadowRoot.getElementById("map")?.replaceChildren(card);}).catch(e=>{m.textContent=e.message;});}else if(this.mapCard){this.mapCard.hass=h;if(this.mapCard.parentNode!==m)m.append(this.mapCard);}}
    this.bindControls();
  }
  reconcile(parent,next,preserve){
    const key=n=>n.nodeType===1?(n.id||n.getAttribute("data-open")||n.getAttribute("data-action")||n.getAttribute("data-info")||n.getAttribute("data-slot")||""):"";
    const compatible=(a,b)=>a&&a.nodeType===b.nodeType&&a.nodeName===b.nodeName&&key(a)===key(b);
    let cursor=parent.firstChild;
    for(const desired of [...next.childNodes]){
      let current=cursor;
      if(!compatible(current,desired)){
        const match=key(desired)?[...parent.childNodes].find(n=>compatible(n,desired)):null;
        if(match){parent.insertBefore(match,cursor);current=match;}
        else{current=desired.cloneNode(true);parent.insertBefore(current,cursor);cursor=current.nextSibling;continue;}
      }
      if(current.nodeType===3){if(current.nodeValue!==desired.nodeValue)current.nodeValue=desired.nodeValue;}
      else if(current.nodeType===1){
        if(current.id!=="map"){
          const input=current.tagName==="INPUT";
          const keepInput=preserve&&this.editing&&input;
          for(const attr of [...current.attributes])if(!desired.hasAttribute(attr.name)&&!(keepInput&&["value","checked"].includes(attr.name)))current.removeAttribute(attr.name);
          for(const attr of [...desired.attributes])if(!(keepInput&&["value","checked"].includes(attr.name))&&current.getAttribute(attr.name)!==attr.value)current.setAttribute(attr.name,attr.value);
          if(input){if(!keepInput){if(current.type==="checkbox")current.checked=desired.checked;else if(current.value!==desired.value)current.value=desired.value;}}
          else this.reconcile(current,desired,preserve);
        }
      }
      cursor=current.nextSibling;
    }
    while(cursor){const n=cursor;cursor=cursor.nextSibling;n.remove();}
  }
  bindControls(){const lock=this.state("doors","lock"),schedule=this.state("climate_control_schedule"),charging=this.state("charging","switch"),programs=Array.isArray(schedule?.attributes.programs)?schedule.attributes.programs:[];
    this.shadowRoot.querySelectorAll("[data-info]").forEach(el=>{const show=e=>{e.stopPropagation();this.dispatchEvent(new CustomEvent("hass-more-info",{detail:{entityId:el.dataset.info},bubbles:true,composed:true}));};el.onclick=show;el.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();show(e);}};});
    this.shadowRoot.querySelectorAll("[data-open]").forEach(b=>b.onclick=()=>{if(b.dataset.open==="lock"){this.call("lock",lock.state==="locked"?"unlock":"lock",{entity_id:lock.entity_id});return;}this.open=this.open===b.dataset.open?"":b.dataset.open;this.editing=false;this.render();});
    this.shadowRoot.querySelectorAll("[data-action]").forEach(b=>b.onclick=()=>{const [d,s,id]=b.dataset.action.split(":");this.call(d,s,{entity_id:id});});
    this.shadowRoot.querySelectorAll("input").forEach(i=>{const begin=()=>{this.editing=true;};i.onpointerdown=begin;i.onfocus=begin;i.oninput=begin;i.onchange=begin;});
    const sf=this.shadowRoot.getElementById("schedule");if(sf)sf.onsubmit=e=>{e.preventDefault();const slot=Number(e.submitter?.dataset.slot);const f=[...sf.querySelectorAll("fieldset")].find(x=>Number(x.dataset.slot)===slot);if(!f)return;const p=programs.map(original=>Number(original.slot)===slot?{slot,enabled:f.querySelector(".enabled").checked,start:f.querySelector(".start").value,days:[...f.querySelectorAll(".days input:checked")].map(x=>x.value)}:original);this.call("stellantis_bridge","set_climate_control_schedule",{entity_id:schedule.entity_id,programs:p});};
    const cf=this.shadowRoot.getElementById("charge");if(cf)cf.onsubmit=e=>{e.preventDefault();this.call("stellantis_bridge","set_delayed_charging_start",{entity_id:charging.entity_id,start:cf.querySelector("input").value});};
  }
}
class StellantisVehicleCardEditor extends HTMLElement {
  setConfig(c){this.config=c;this.render();}
  set hass(h){this._hass=h;this.render();}
  render(){if(!this._hass||!this.config)return;const h=this._hass;const ids=[...new Set(Object.values(h.entities||{}).filter(e=>e.platform==="stellantis_bridge"&&e.device_id).map(e=>e.device_id))];this.replaceChildren();const select=document.createElement("select");select.style.width="100%";for(const id of ["",...ids]){const o=document.createElement("option");o.value=id;o.textContent=h.devices?.[id]?.name_by_user||h.devices?.[id]?.name||"Select vehicle";select.append(o);}select.value=this.config.device||"";select.onchange=()=>{this.config={...this.config,device:select.value};this.dispatchEvent(new CustomEvent("config-changed",{detail:{config:this.config},bubbles:true,composed:true}));};this.append(select);}
}
if(!customElements.get("stellantis-vehicle-card"))customElements.define("stellantis-vehicle-card",StellantisVehicleCard);
if(!customElements.get("stellantis-vehicle-card-editor"))customElements.define("stellantis-vehicle-card-editor",StellantisVehicleCardEditor);
window.customCards=window.customCards||[];
if(!window.customCards.some(c=>c.type==="stellantis-vehicle-card"))window.customCards.push({type:"stellantis-vehicle-card",name:"Stellantis Vehicle Card",description:"Vehicle status and controls for Stellantis Bridge",preview:true});
