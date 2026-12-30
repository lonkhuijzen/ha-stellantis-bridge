class StellantisVehicleCard extends HTMLElement {
  vehiclePicture(image){
    if(!image)return image;
    const entity=this.state("vehicle","image");
    const key=JSON.stringify([this._hass?.user?.id,this.config.device,entity?.entity_id,entity?.attributes?.image_last_updated||entity?.state]);
    const cache=StellantisVehicleCard.pictureCache??=new Map();
    if(this._pictureKey!==key){this._pictureKey=key;this._picturePending=null;}
    let entry=cache.get(key);
    if(!entry){
      entry={picture:null,promise:null};
      cache.set(key,entry);
      if(cache.size>32)cache.delete(cache.keys().next().value);
      entry.promise=new Promise(resolve=>{
        const source=new Image();
        source.onload=()=>{
          try{
            const w=source.naturalWidth,h=source.naturalHeight;
            const canvas=document.createElement("canvas");canvas.width=w;canvas.height=h;
            const ctx=canvas.getContext("2d",{willReadFrequently:true});ctx.drawImage(source,0,0);
            const pixels=ctx.getImageData(0,0,w,h).data;
            let left=w,right=-1,top=h,bottom=-1;
            for(let y=0;y<h;y++)for(let x=0;x<w;x++)if(pixels[(y*w+x)*4+3]>16){left=Math.min(left,x);right=Math.max(right,x);top=Math.min(top,y);bottom=Math.max(bottom,y);}
            if(right>=left&&bottom>=top){
              const cropped=document.createElement("canvas");cropped.width=right-left+1;cropped.height=bottom-top+1;
              cropped.getContext("2d").drawImage(source,left,top,cropped.width,cropped.height,0,0,cropped.width,cropped.height);
              entry.picture=cropped.toDataURL("image/png");
            }
          }catch{}
          resolve();
        };
        source.onerror=()=>{cache.delete(key);resolve();};
        source.src=image;
      });
    }
    if(!entry.picture&&this._picturePending!==entry){
      this._picturePending=entry;
      entry.promise.then(()=>{if(this._pictureKey===key&&entry.picture)this.render();});
    }
    return entry.picture||image;
  }

  constructor(){super();this.attachShadow({mode:"open"});this.open="";this.busy=false;}
  // Lovelace reconnects cached views. ha-map rebuilds its WebGL context on
  // every connection, so keep only the first rendered view, never a live map.
  connectedCallback(){
    if(!this.mapFrame)return;
    const mount=this.shadowRoot.getElementById("map");
    if(!mount||!this.sameMapView(this.mapFrame)){this.resetMapFrame();return;}
    const {canvas,x,y,width,height,credit,radius,chrome,geometry,markerShadow,markerFilter}=this.mapFrame;
    if(Math.abs(mount.getBoundingClientRect().width-geometry.mountWidth)>1){this.resetMapFrame();return;}
    const preview=document.createElement("div");
    preview.className="map-preview";
    preview.style.cssText=`inset:auto;left:${geometry.left}px;top:${geometry.top}px;width:${geometry.width}px;height:${geometry.height}px;border-radius:${radius};`;
    mount.style.minHeight=`${geometry.mountHeight}px`;
    preview.setAttribute("aria-hidden","true");
    preview.inert=true;
    const marker=document.createElement("ha-entity-marker");
    Object.assign(marker,{entityId:this.mapEntity,showIcon:true,floating:true});
    marker.style.cssText=`position:absolute;left:${x}%;top:${y}%;width:${width}px;height:${height}px;--ha-marker-size:${width}px`;
    marker.style.boxShadow=markerShadow;
    marker.style.filter=markerFilter;
    const attribution=document.createElement("small");
    attribution.textContent=credit;
    attribution.insertAdjacentHTML("beforeend",this.icon("information"));
    const controls=document.createElement("div");
    controls.className="map-preview-controls";
    controls.innerHTML='<div class="map-preview-zoom">'+this.icon("plus")+this.icon("minus")+'</div><div class="map-preview-center">'+this.icon("crosshairs-gps")+'</div>';
    preview.append(canvas,marker);
    Promise.resolve(marker.updateComplete).then(()=>{
      const icon=marker.shadowRoot?.querySelector("ha-icon,ha-state-icon");
      if(icon)icon.style.translate="0 -3px";
    });
    if(chrome?.length){for(const node of chrome)preview.append(node.cloneNode(true));}else preview.append(controls,attribution);
    mount.append(preview);
    this.mapPreview=preview;
    this.previewTimeout=setTimeout(()=>this.hideMapPreview(),5000);
  }

  disconnectedCallback(){
    this.hideMapPreview();
    this.drawObserver?.disconnect();
    this.drawObserver=null;
  }

  hideMapPreview(){
    clearTimeout(this.previewTimeout);
    if(this.mapPreview){this.mapPreview.parentElement?.style.removeProperty("min-height");this.mapPreview.remove();}
    this.mapFrame?.canvas.remove();
    this.mapPreview=null;
  }

  resetMapFrame(){
    this.hideMapPreview();
    this.mapFrame=null;
    this.drawObserver?.disconnect();
    this.drawObserver=null;
  }

  mapView(){
    const h=this._hass,loc=h?.states[this.mapEntity];
    const {latitude,longitude,gps_accuracy}=loc?.attributes||{};
    if(!Number.isFinite(latitude)||!Number.isFinite(longitude)||Math.abs(latitude)>90||Math.abs(longitude)>180||
       ["unavailable","unknown"].includes(loc.state))return null;
    return {connection:h.connection,key:JSON.stringify([h.user?.id,this.config.device,
      this.mapEntity,latitude,longitude,gps_accuracy,h.language,h.themes?.darkMode,h.themes?.theme])};
  }

  sameMapView(frame){
    const view=this.mapView();
    return view&&frame.connection===view.connection&&frame.key===view.key;
  }

  watchMapDraw(event){
    // ha-map signals engine readiness before MapLibre's first load event.
    // Read the canvas in the same frame as HA's "drawn" class change, before
    // WebGL discards the buffer. Other renderers continue with the normal map.
    const host=event.composedPath().find(node=>node.localName==="ha-map");
    const layer=host?.shadowRoot?.getElementById("map");
    const view=this.mapView();
    this.drawObserver?.disconnect();
    if(!layer||layer.classList.contains("drawn")||!view||!this.isConnected){this.hideMapPreview();return;}
    const observer=new MutationObserver(()=>{
      if(!layer.classList.contains("drawn"))return;
      observer.disconnect();
      this.drawObserver=null;
      if(!this.isConnected||!this.sameMapView(view))return;
      if(this.mapPreview){
        clearTimeout(this.previewTimeout);
        this.previewTimeout=setTimeout(()=>this.hideMapPreview(),160);
      }
      if(this.mapFrame)return;
      const source=layer.querySelector("canvas.maplibregl-canvas");
      const pin=layer.querySelector("ha-entity-marker");
      if(!source?.width||!source.height||pin?.entityId!==this.mapEntity)return;
      const rect=source.getBoundingClientRect(),box=pin.getBoundingClientRect();
      if(!rect.width||!rect.height||!box.width||!box.height)return;
      const x=100*(box.left-rect.left)/rect.width;
      const y=100*(box.top-rect.top)/rect.height;
      if(x<0||x>=100||y<0||y>=100)return;
      const canvas=document.createElement("canvas");
      const scale=Math.min(1,1280/source.width);
      canvas.width=Math.round(source.width*scale);
      canvas.height=Math.round(source.height*scale);
      try{
        const ctx=canvas.getContext("2d");
        ctx.drawImage(source,0,0,canvas.width,canvas.height);
        if(!ctx.getImageData(0,0,1,1).data[3])return;
      }catch{return;}
      const credit=layer.querySelector(".maplibregl-ctrl-attrib-inner")?.textContent||"";
      const mount=this.shadowRoot.getElementById("map");
      const outer=mount.getBoundingClientRect();
      const geometry={left:rect.left-outer.left-mount.clientLeft,top:rect.top-outer.top-mount.clientTop,width:rect.width,height:rect.height,mountWidth:outer.width,mountHeight:outer.height};
      let radius="0px";
      for(let node=source;node&&node!==mount;node=node.parentElement||node.getRootNode()?.host){
        const style=getComputedStyle(node),bounds=node.getBoundingClientRect();
        if(Math.abs(bounds.width-rect.width)<1&&Math.abs(bounds.height-rect.height)<1&&style.borderRadius!=="0px") {radius=style.borderRadius;break;}
      }
      const chrome=[];
      // Preserve the actual rendered control geometry and styling, not guessed offsets.
      const copy=(node)=>{
        const clone=node.cloneNode(false);
        if(node.nodeType!==1)return clone;
        const style=getComputedStyle(node);
        for(const key of style)clone.style?.setProperty(key,style.getPropertyValue(key));
        for(const child of node.childNodes)clone.append(copy(child));
        if(node.shadowRoot){const shadow=clone.shadowRoot||clone.attachShadow({mode:"open"});shadow.replaceChildren(...Array.from(node.shadowRoot.childNodes,copy));}
        return clone;
      };
      for(const control of layer.querySelectorAll(".maplibregl-ctrl-top-left,.maplibregl-ctrl-top-right,.maplibregl-ctrl-bottom-left,.maplibregl-ctrl-bottom-right")){
        try{
          const bounds=control.getBoundingClientRect();
          if(!bounds.width||!bounds.height)continue;
          const clone=copy(control);
          clone.style.cssText+=` ;position:absolute;left:${bounds.left-rect.left}px;top:${bounds.top-rect.top}px;right:auto;bottom:auto;width:${bounds.width}px;height:${bounds.height}px;margin:0;pointer-events:none;`;
          for(const info of clone.querySelectorAll(".maplibregl-ctrl-attrib-button"))info.style.translate="0px 0";
          chrome.push(clone);
        }catch{/* Use the existing preview controls if native controls cannot be copied. */ }
      }
      this.mapFrame={...view,canvas,x,y,width:box.width,height:box.height,credit,radius,chrome,geometry,markerShadow:getComputedStyle(pin).boxShadow,markerFilter:getComputedStyle(pin).filter};
    });
    this.drawObserver=observer;
    observer.observe(layer,{attributes:true,attributeFilter:["class"]});
  }
  setConfig(c){if(!c.device)throw Error("Select a Stellantis vehicle");this.config=c;this.climateDraft=null;this._trackedIds=null;this.render();}
  set hass(h){
    const previous=this._hass;this._hass=h;
    if(!this.config)return;
    if(this.mapFrame&&!this.sameMapView(this.mapFrame))this.resetMapFrame();
    const registryChanged=!previous||previous.entities!==h.entities||previous.devices!==h.devices||this._trackedDevice!==this.config.device;
    if(registryChanged||!this._trackedIds){
      this._trackedDevice=this.config.device;
      this._trackedIds=Object.values(h.entities||{}).filter(e=>e.platform==="stellantis_bridge"&&e.device_id===this.config.device).map(e=>e.entity_id);
    }
    if(registryChanged||previous.language!==h.language||previous.locale!==h.locale||this._trackedIds.some(id=>previous.states[id]!==h.states[id]))this.render(true);
  }
  getCardSize(){return 7;}
  static getConfigElement(){return document.createElement("stellantis-bridge-vehicle-card-editor");}
  static getStubConfig(h){return {device:Object.values(h.entities||{}).find(e=>e.platform==="stellantis_bridge")?.device_id||""};}
  entity(key,domain="sensor"){const h=this._hass;return Object.values(h.entities||{}).find(e=>e.device_id===this.config.device&&e.platform==="stellantis_bridge"&&e.entity_id.startsWith(domain+".")&&(e.translation_key===key||e.unique_id?.endsWith("_"+key)||e.entity_id.endsWith("_"+key)))?.entity_id;}
  state(k,d){return this._hass.states[this.entity(k,d)];}
  esc(v){return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
  value(k,d){const s=this.state(k,d);if(!s)return "—";let value=this._hass.formatEntityState(s);const unit=s.attributes.unit_of_measurement;if(unit&&s.state.trim()!==""&&Number.isFinite(Number(s.state))&&!String(value).trim().endsWith(unit)){value=String(value)+" "+unit;}return '<span class="info" role="button" tabindex="0" data-info="'+this.esc(s.entity_id)+'">'+this.esc(value)+'</span>';}
  icon(i){return '<ha-icon icon="mdi:'+i+'"></ha-icon>';}
  async call(domain,service,data,actionKey){if(this.busy)return;this.busy=true;const key=actionKey??[["charging","switch"],["climate_control","switch"],["wake_up","button"],["doors","lock"],["lights","button"],["horn","button"]].find(([k,d])=>domain===d&&data.entity_id===this.entity(k,d))?.[0];this.error="";this.actionResults??={};this.actionTimers??={};if(key){clearTimeout(this.actionTimers[key]);delete this.actionResults[key];this.pendingAction=key;this.render(true);}try{await this._hass.callService(domain,service,data);this.editing=false;if(key==="climate_save")this.climateDraft=null;if(key)this.actionResults[key]="success";}catch(e){this.error=e.message||String(e);if(key)this.actionResults[key]="failure";}finally{this.busy=false;if(key){this.pendingAction=null;this.actionTimers[key]=setTimeout(()=>{delete this.actionResults[key];this.render(true);},3000);}this.render();}}
  render(preserve=false){if(!this.config||!this._hass)return;const h=this._hass,c=this.config,nl=(h.language||"").startsWith("nl"),t=(a,b)=>nl?a:b;
    const name=c.name||h.devices?.[c.device]?.name_by_user||h.devices?.[c.device]?.name||"Stellantis";
    const image=this.state("vehicle","image"),charging=this.state("charging","switch"),climate=this.state("climate_control","switch"),schedule=this.state("climate_control_schedule"),lock=this.state("doors","lock"),loc=this.state("location","device_tracker");
    const bar=(k,r,i,color)=>{let s=this.state(k);if(!s)return "";const n=Number(s.state),valid=!["unknown","unavailable",""].includes(s.state)&&Number.isFinite(n),p=valid?Math.max(0,Math.min(100,n)):0;let speed="";if(k==="high_voltage_battery_state_of_charge"){const active=this.state("charging_status")?.state==="InProgress";i=active?"battery-charging":"battery";const rate=this.state("charging_speed");if(active&&rate&&!["unknown","unavailable"].includes(rate.state))speed='<small class="charge-speed">'+this.value("charging_speed")+'</small>';}return '<div class="line">'+this.icon(i)+' <b>'+this.value(k)+'</b>'+speed+'<span>'+this.value(r)+'</span></div><div class="track"><div style="width:'+p+'%;background:'+color+'"></div></div>';};
    const tile=(key,icon,label,value)=>{const s=key==="charging"?charging:climate,k=key==="charging"?"charging":"climate_control",pending=this.pendingAction===k,result=this.actionResults?.[k],active=key==="charging"?this.state("charging_status")?.state==="InProgress":s.state==="on",delayed=key==="charging"&&this.state("charging_cable","binary_sensor")?.state==="on"&&this.state("charging_status")?.state==="Delayed",on=s.state==="on";return '<div class="tile direct-tile'+(active?' active':delayed?' delayed':'')+'">'+this.icon(icon)+'<b>'+label+'</b><div class="tile-bottom"><small>'+value+'</small><button role="switch" aria-label="'+this.esc(label)+'" aria-checked="'+on+'" class="tile-toggle'+(on?' on':'')+(pending?' refreshing':result?' refresh-'+result:'')+'" data-action="switch:'+(on?'turn_off':'turn_on')+':'+this.esc(s.entity_id)+'" '+(pending||["unknown","unavailable"].includes(s.state)?'disabled':'')+'>'+(pending?this.icon("loading"):result?this.icon(result==="success"?"check":"close"):'<span></span>')+'</button></div></div>';};
    const action=(key,domain,service,label,icon)=>{let id=this.entity(key,domain);const result=this.actionResults?.[key];const pending=this.pendingAction===key;return id?'<button '+(pending?'class="refreshing" aria-busy="true" ':result?'class="refresh-'+result+'" ':'')+'data-action="'+domain+':'+service+':'+id+'" '+(pending||!h.states[id]||(h.states[id].state==="unavailable"||(domain!=="button"&&h.states[id].state==="unknown"))?"disabled":"")+'>'+this.icon(pending&&key!=="wake_up"?"loading":icon)+(label?'<small>'+label+'</small>':"")+'</button>':"";};
    const toggle=(key,s)=>action(key,"switch",s.state==="on"?"turn_off":"turn_on",s.state==="on"?t("Uitschakelen","Turn off"):t("Inschakelen","Turn on"),"power");
    let programs=this.climateDraft??(Array.isArray(schedule?.attributes.programs)?schedule.attributes.programs:[]);
    const days=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"],labels=nl?["Ma","Di","Wo","Do","Vr","Za","Zo"]:days;
    const save=(key,attrs="",label=t("Opslaan","Save"),type="submit")=>{const pending=this.pendingAction===key,result=this.actionResults?.[key];return '<button type="'+type+'" '+attrs+' '+(pending?'class="refreshing" aria-busy="true" disabled':result?'class="refresh-'+result+'"':'')+'>'+'<span class="save-label">'+label+'</span>'+(pending?'<span class="save-spinner" aria-hidden="true"></span>':result?this.icon(result==="success"?"check":"close"):"")+'</button>';};
    const tab=(key,icon,label)=>'<button class="schedule-tab'+(this.open===key?' selected':'')+'" aria-label="'+(key==="charge_schedule"?t("Laadschema","Charging schedule"):key==="climate_schedule"?t("Klimaatschema","Climate schedule"):label)+'" aria-expanded="'+(this.open===key)+'" data-open="'+key+'">'+this.icon(icon)+'<small>'+label+'</small></button>';
    let panel="";
    const remotePanel=(key,domain,service,title,description,label)=>{
      const s=this.state(key,domain);if(!s)return "";
      const disabled=s.state==="unavailable"||(domain==="lock"&&!["locked","unlocked"].includes(s.state));
      return '<section class="schedule-panel"><b>'+title+'</b><div class="remote-row"><small>'+description+'</small>'+save(key,'data-action="'+domain+':'+service+':'+this.esc(s.entity_id)+'" '+(disabled?'disabled':''),label,"button")+'</div></section>';
    };
    if(this.open==="doors"&&lock)panel=remotePanel("doors","lock",lock.state==="locked"?"unlock":"lock",t("Centrale vergrendeling","Central locking"),this.value("doors","lock"),lock.state==="locked"?t("Ontgrendelen","Unlock"):t("Vergrendelen","Lock"));
    if(this.open==="lights")panel=remotePanel("lights","button","press",t("Lichten","Lights"),t("Lichten op afstand","Remote lights"),t("Activeren","Activate"));
    if(this.open==="horn")panel=remotePanel("horn","button","press",t("Claxon","Horn"),t("Claxon op afstand","Remote horn"),t("Activeren","Activate"));
    if(this.open==="climate_schedule"){panel='<section class="schedule-panel"><b>'+t("Klimaatschema","Climate schedule")+'</b>'+(Array.isArray(schedule?.attributes.programs)?'<form id="schedule">'+programs.map((p,i)=>'<fieldset data-slot="'+Number(p.slot)+'"><legend>'+t("Programma","Program")+' '+Number(p.slot)+'</legend><div class="program-header"><label><input type="checkbox" class="enabled" '+(p.enabled?"checked":"")+'> '+t("Actief","Enabled")+'</label>'+(schedule.attributes.supports_delete===true?'<button type="button" class="program-delete" data-remove-slot="'+Number(p.slot)+'" aria-label="'+t("Verwijderen","Remove")+'" '+(this.busy?"disabled":"")+'>'+this.icon("delete-outline")+'</button>':'')+'<input class="start" type="time" required value="'+this.esc(p.start)+'">'+'</div><div class="days">'+days.map((d,j)=>'<label><input type="checkbox" value="'+d+'" '+(p.days||[]).includes(d).toString().replace("true","checked").replace("false","")+'>'+labels[j]+'</label>').join("")+'</div></fieldset>').join("")+'<div class="schedule-save climate-footer"><button type="button" class="program-add" id="add-program" aria-label="'+t("Programma toevoegen","Add program")+'" '+(programs.length>=4||this.busy?"disabled":"")+'>'+this.icon("plus")+'</button>'+save("climate_save")+'</div></form>':"")+'</section>';}
    if(this.open==="charge_schedule"&&charging){panel='<section class="schedule-panel charge-panel"><b>'+t("Laadschema","Charging schedule")+'</b>'+'<form id="charge" class="remote-row"><label>'+t("Uitgestelde start","Delayed start")+' <input type="time" required value="'+this.esc(charging.attributes.delayed_charging_start||"")+'"></label>'+save("charge_save")+'</form></section>'+panel;}
    const rows=[["odometer",t("Kilometerstand","Odometer")],["outside_temperature",t("Buitentemperatuur","Outside temperature")],["high_voltage_battery_temperature",t("Accutemperatuur","Battery temperature")],["high_voltage_battery_residual_energy",t("Resterende energie","Remaining energy")],["days_to_service",t("Onderhoud","Service")],["distance_to_service",t("Afstand tot onderhoud","Distance to service")]];
    const template=document.createElement("template");template.innerHTML='<style>:host{display:block}ha-card{padding:16px;color:var(--primary-text-color)}header,.line,.row{display:flex;align-items:center;gap:8px;justify-content:space-between}h2{margin:0;font-size:22px}small{color:var(--secondary-text-color)}.hero-frame{width:100%;min-width:0;height:160px;overflow:hidden}.hero{width:100%;height:160px;object-fit:contain;object-position:center bottom;pointer-events:none}.track{height:7px;background:var(--divider-color);border-radius:8px;overflow:hidden;margin:6px 0 14px}.track div{height:100%;border-radius:8px}.line > span:not(.info){margin-left:auto}.line > .info{margin-left:0}.charge-speed{white-space:nowrap}.tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}button{font:inherit;color:inherit;background:var(--secondary-background-color);border:1px solid var(--divider-color);border-radius:12px;padding:10px;cursor:pointer}button:disabled{opacity:.45;cursor:default}.tile.active{background:rgba(46,160,90,.18);border-color:var(--success-color,#39936b)}.tile.active ha-icon,.tile.active b{color:var(--success-color,#39936b)}.tile{display:grid;grid-template-columns:24px minmax(0,1fr);align-items:center;gap:5px 8px;text-align:left}.tile b{text-align:right;justify-self:end}.tile small{grid-column:1 / -1;text-align:right;justify-self:end}.actions{display:flex;flex-wrap:nowrap;gap:8px;margin-top:12px}.actions button{flex:1;min-width:0;padding:5px 4px;display:grid;justify-items:center;align-content:start;grid-template-rows:24px auto;gap:4px;min-height:56px}.actions small{text-align:center;line-height:1.15;font-size:11px}.row{padding:7px 0}.row small,.row b{font-size:inherit}section{margin:10px 0;padding:10px;border:1px solid var(--divider-color);border-radius:12px}fieldset{border:1px solid var(--divider-color);border-radius:8px;margin:10px 0;padding:10px}.program-header{display:flex;align-items:center;justify-content:space-between;gap:6px}.program-header input[type=time]{margin:0;min-width:0}.program-header button{margin-left:auto;flex-shrink:0}.days{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}.days label{display:grid;justify-items:center}input{color:inherit;background:var(--card-background-color);font:inherit}#charge{display:flex;align-items:center;justify-content:space-between;gap:8px}#charge button{margin-left:auto;flex-shrink:0}input[type=time]{margin:8px;border:1px solid var(--divider-color);border-radius:12px;padding:8px 10px}a{color:var(--primary-color)}button.refreshing:disabled{opacity:1}button.refreshing ha-icon{display:inline-block;transform-origin:center;animation:stellantis-spin 1s linear infinite}header>button.refreshing ha-icon{display:flex;width:24px;height:24px;align-items:center;justify-content:center;transform-origin:50% 50%}@keyframes stellantis-spin{to{transform:rotate(360deg)}}button.refresh-success ha-icon{color:var(--success-color,#39936b)}button.refresh-failure ha-icon{color:var(--error-color,#db4437)}button[type=submit].refresh-success{color:var(--success-color,#39936b)}button[type=submit].refresh-failure{color:var(--error-color,#db4437)}.direct-tile{background:var(--secondary-background-color);border:1px solid var(--divider-color);border-radius:12px;padding:10px}.direct-tile.delayed{background:rgba(233,154,50,.12);border-color:#e99a32}.direct-tile.delayed>ha-icon,.direct-tile.delayed>b{color:#e99a32}.tile-bottom{grid-column:1/-1;display:flex;align-items:center;justify-content:space-between;gap:6px}.tile-bottom small{text-align:left}.tile-toggle{flex-shrink:0;width:36px;height:22px;border:0;border-radius:20px;padding:3px;background:#888;display:flex;align-items:center;justify-content:flex-start}.tile-toggle.on{background:var(--success-color,#39936b);justify-content:flex-end}.tile-toggle span{width:16px;height:16px;background:white;border-radius:50%}.tile-toggle ha-icon{--mdc-icon-size:16px;color:white!important}.tile-toggle.refresh-success{background:var(--success-color,#39936b)}.tile-toggle.refresh-failure{background:var(--error-color,#db4437)}.tile-toggle.refreshing{justify-content:center}.actions{--schedule-accent:#1689e8;align-items:stretch}.actions .schedule-tab.selected{background:#0966ba;border-color:#339af0;color:white}.actions .schedule-tab.selected small{color:white}.schedule-panel{position:relative;margin:12px 0 10px;padding:14px 10px;border-color:#528ac4;background:color-mix(in srgb,var(--card-background-color) 94%,#528ac4 6%);border-radius:12px;overflow:hidden}.schedule-panel fieldset{background:color-mix(in srgb,var(--card-background-color) 90%,#528ac4 10%)}.schedule-panel .program-header label{display:flex;align-items:center;gap:6px}.schedule-panel .enabled{appearance:none;-webkit-appearance:none;width:36px;height:22px;border-radius:20px;background:#687583;position:relative;margin:0;flex-shrink:0;cursor:pointer}.schedule-panel .enabled:checked{background:#1689e8}.schedule-panel .enabled:after{content:"";position:absolute;top:3px;left:3px;width:16px;height:16px;border-radius:50%;background:white}.schedule-panel .enabled:checked:after{left:17px}.schedule-panel .days{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:5px}.schedule-panel .days label{position:relative;border:1px solid var(--divider-color);border-radius:8px;padding:7px 0;gap:3px;background:var(--secondary-background-color);cursor:pointer;font-size:12px}.schedule-panel .days label:has(input:checked){background:#0966ba;border-color:#339af0;color:white}.schedule-panel .days input{position:absolute;opacity:0;width:100%;height:100%;margin:0;cursor:pointer}.schedule-panel .days label:focus-within,.schedule-panel .enabled:focus-visible{outline:2px solid #339af0;outline-offset:2px}.schedule-panel button:is([type=submit],[data-action]){background:#0966ba;border-color:#339af0;color:white}.schedule-panel button:is([type=submit],[data-action]){position:relative;white-space:nowrap}.schedule-panel button:is([type=submit],[data-action]) ha-icon{position:absolute;inset:0;margin:auto;width:24px;height:24px;display:flex;align-items:center;justify-content:center;color:white}.schedule-panel button:is([type=submit],[data-action]):has(ha-icon) .save-label{visibility:hidden}.schedule-panel button:is([type=submit],[data-action]).refreshing .save-label{visibility:hidden}.schedule-panel .save-spinner{position:absolute;inset:0;margin:auto;box-sizing:border-box;width:24px;height:24px;border:2px solid rgba(255,255,255,.25);border-top-color:white;border-radius:50%;animation:stellantis-spin 1s linear infinite}.schedule-panel button:is([type=submit],[data-action]),.schedule-panel input[type=time]{box-sizing:border-box;height:32px;padding:0 10px;border-radius:8px}.schedule-panel button:is([type=submit],[data-action]){display:inline-flex;align-items:center;justify-content:center}.schedule-panel button:is([type=submit],[data-action]).refresh-success{background:var(--success-color,#39936b);color:white}.schedule-panel button:is([type=submit],[data-action]).refresh-failure{background:var(--error-color,#db4437);color:white}.remote-row{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:10px}#charge label{display:flex;align-items:center;gap:8px;font-size:smaller;color:var(--secondary-text-color);min-width:0}#charge input[type=time]{margin:0;min-width:0;min-height:0;max-height:32px;appearance:none;-webkit-appearance:none;color:var(--primary-text-color);font-size:var(--ha-font-size-m,14px)}.program-delete,.program-add{height:32px;min-width:32px;padding:0 6px;border-radius:8px;display:inline-flex;align-items:center;justify-content:center}.program-delete{margin-left:0!important}.program-header .start{margin-left:auto!important}.schedule-save.climate-footer{justify-content:space-between}.schedule-save{display:flex;justify-content:flex-end;margin-top:12px}.info{cursor:pointer}.error{color:var(--error-color)}.map-preview{position:absolute;inset:0;pointer-events:none;z-index:1;overflow:hidden}.map-preview canvas{width:100%;height:100%;display:block}.map-preview-controls{position:absolute;top:8px;left:8px;display:grid;gap:12px;color:var(--primary-text-color)}.map-preview-zoom,.map-preview-center{display:grid;background:var(--card-background-color);border-radius:4px;overflow:hidden;box-shadow:0 1px 4px #0004}.map-preview-controls ha-icon{display:flex;align-items:center;justify-content:center;width:30px;height:29px;--mdc-icon-size:20px}.map-preview-zoom ha-icon+ha-icon{border-top:1px solid var(--divider-color)}.map-preview small{position:absolute;bottom:8px;right:8px;display:flex;align-items:center;gap:5px;color:var(--primary-text-color);background:var(--card-background-color);border-radius:14px;padding:3px 6px;font:12px sans-serif}.map-preview small ha-icon{--mdc-icon-size:16px;width:16px;height:16px;translate:0px 0}.map{position:relative;isolation:isolate;margin:12px 0;overflow:hidden;border-radius:12px}</style><ha-card><header><div><h2>'+this.esc(name)+'</h2><small>'+this.value("motorization")+'</small></div>'+action("wake_up","button","press","","refresh")+'</header>'+(image?.attributes.entity_picture?'<div class="hero-frame"><img class="hero" src="'+this.esc(this.vehiclePicture(image.attributes.entity_picture))+'"></div>':"")+(this.state("fuel_level")?bar("fuel_level","fuel_range","fuel","#528ac4"):'<div class="line" aria-hidden="true" style="visibility:hidden">'+this.icon("fuel")+'</div><div class="track" aria-hidden="true" style="visibility:hidden"></div>')+bar("high_voltage_battery_state_of_charge","electric_range","battery-charging","#39936b")+'<div class="tiles">'+(charging?tile("charging","power-plug",t("Laden","Charging"),this.value("charging_status")):"")+(climate?tile("climate","fan",t("Klimaatregeling","Climate control"),this.value("climate_control_status")):"")+'</div>'+(!["doors","lights","horn","charge_schedule","climate_schedule"].includes(this.open)?panel:"")+(loc?'<div class="map" id="map"></div>':"")+rows.filter(([k])=>this.state(k)).map(([k,l])=>'<div class="row"><small>'+l+'</small><b>'+this.value(k)+'</b></div>').join("")+'<div class="actions">'+(lock?tab("doors",lock.state==="locked"?"lock":"lock-open",t("Slot","Lock")):"")+(this.entity("lights","button")?tab("lights","car-light-high",t("Lichten","Lights")):"")+(this.entity("horn","button")?tab("horn","bullhorn",t("Claxon","Horn")):"")+(charging?tab("charge_schedule","lightning-bolt",t("Schema","Schedule")):"")+(schedule?tab("climate_schedule","fan",t("Schema","Schedule")):"")+'</div>'+(["doors","lights","horn","charge_schedule","climate_schedule"].includes(this.open)?panel:"")+(this.error?'<p class="error">'+this.esc(this.error)+'</p>':"")+'</ha-card>';
    this.reconcile(this.shadowRoot,template.content,preserve);
    if(!loc){
      this.resetMapFrame();
      this.mapToken=this.mapEntity=this.mapCard=null;
    }else{
      const mount=this.shadowRoot.getElementById("map");
      const id=loc.entity_id;
      if(this.mapEntity!==id){
        this.resetMapFrame();
        this.mapEntity=id;
        this.mapCard=null;
        mount.replaceChildren();
        const token=this.mapToken={};
        window.loadCardHelpers().then(helpers=>{
          if(this.mapToken!==token)return;
          const card=helpers.createCardElement({type:"map",entities:[{entity:id,icon:"mdi:car",label_mode:"icon"}],default_zoom:15,aspect_ratio:"16:9",hours_to_show:0});
          this.mapCard=card;
          card.addEventListener("editing-available-changed",event=>this.watchMapDraw(event));
          card.hass=this._hass;
          this.shadowRoot.getElementById("map")?.replaceChildren(card);
        }).catch(e=>{if(this.mapToken===token)mount.textContent=e.message;});
      }else if(this.mapCard){
        this.mapCard.hass=h;
        if(this.mapCard.parentNode!==mount)mount.append(this.mapCard);
      }
    }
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
    this.shadowRoot.querySelectorAll("[data-open]").forEach(b=>b.onclick=()=>{this.open=this.open===b.dataset.open?"":b.dataset.open;this.climateDraft=null;this.editing=false;this.render();});
    this.shadowRoot.querySelectorAll("[data-action]").forEach(b=>b.onclick=()=>{const [d,s,id]=b.dataset.action.split(":");this.call(d,s,{entity_id:id});});
    this.shadowRoot.querySelectorAll("input").forEach(i=>{const begin=()=>{this.editing=true;};i.onpointerdown=begin;i.onfocus=begin;i.oninput=begin;i.onchange=begin;});
    const sf=this.shadowRoot.getElementById("schedule");if(sf){
      const read=()=>[...sf.querySelectorAll("fieldset")].map(f=>({slot:Number(f.dataset.slot),enabled:f.querySelector(".enabled").checked,start:f.querySelector(".start").value,days:[...f.querySelectorAll(".days input:checked")].map(x=>x.value)}));
      const draft=p=>{this.climateDraft=p;this.editing=true;this.render(false);};
      sf.querySelectorAll("[data-remove-slot]").forEach(b=>b.onclick=()=>{if(!this.busy)draft(read().filter(p=>p.slot!==Number(b.dataset.removeSlot)));});
      const add=sf.querySelector("#add-program");if(add)add.onclick=()=>{if(this.busy)return;const p=read(),slot=[1,2,3,4].find(n=>!p.some(x=>x.slot===n));if(slot)draft([...p,{slot,enabled:false,start:"08:00",days:[]}].sort((a,b)=>a.slot-b.slot));};
      sf.onsubmit=e=>{e.preventDefault();const p=read();this.climateDraft=p;this.call("stellantis_bridge","set_climate_control_schedule",{entity_id:schedule.entity_id,programs:p},"climate_save");};
    }
    const cf=this.shadowRoot.getElementById("charge");if(cf)cf.onsubmit=e=>{e.preventDefault();this.call("stellantis_bridge","set_delayed_charging_start",{entity_id:charging.entity_id,start:cf.querySelector("input").value},"charge_save");};
  }
}
class StellantisVehicleCardEditor extends HTMLElement {
  setConfig(c){this.config=c;this.render();}
  set hass(h){this._hass=h;this.render();}
  render(){
    if(!this._hass||!this.config)return;
    const h=this._hass;
    const ids=[...new Set(Object.values(h.entities||{}).filter(e=>e.platform==="stellantis_bridge"&&e.device_id).map(e=>e.device_id))];
    if(!this._vehicleSelect){
      const select=document.createElement("select");select.style.width="100%";
      select.onchange=()=>{this.config={...this.config,device:select.value};this.dispatchEvent(new CustomEvent("config-changed",{detail:{config:this.config},bubbles:true,composed:true}));};
      this._vehicleSelect=select;this.append(select);
    }
    const select=this._vehicleSelect;
    const options=["",...ids].map(id=>[id,h.devices?.[id]?.name_by_user||h.devices?.[id]?.name||"Select vehicle"]);
    const signature=JSON.stringify(options);
    if(signature!==this._vehicleOptions){
      this._vehicleOptions=signature;
      select.replaceChildren(...options.map(([id,name])=>{const o=document.createElement("option");o.value=id;o.textContent=name;return o;}));
    }
    if(select.value!==(this.config.device||""))select.value=this.config.device||"";
  }
}
if(!customElements.get("stellantis-bridge-vehicle-card"))customElements.define("stellantis-bridge-vehicle-card",StellantisVehicleCard);
if(!customElements.get("stellantis-bridge-vehicle-card-editor"))customElements.define("stellantis-bridge-vehicle-card-editor",StellantisVehicleCardEditor);
window.customCards=window.customCards||[];
if(!window.customCards.some(c=>c.type==="stellantis-bridge-vehicle-card"))window.customCards.push({type:"stellantis-bridge-vehicle-card",name:"Stellantis Bridge Vehicle Card",description:"Vehicle status and controls for Stellantis Bridge",preview:true});


class StellantisBridgeQuickCard extends StellantisVehicleCard {
  setConfig(c){super.setConfig(c);}
  set hass(h){
    const previous=this._hass;
    super.hass=h;
    if(this.config&&previous&&["connected_vehicle","charging_power","session_energy","charging_current"].some(k=>previous.states[this.config[k]]!==h.states[this.config[k]]))this.render();
  }
  getCardSize(){return 4;}
  static getConfigElement(){return document.createElement("stellantis-bridge-quick-card-editor");}
  render(){
    if(!this.config||!this._hass)return;
    const c=this.config,h=this._hass,nl=(h.language||"").startsWith("nl"),t=(a,b)=>nl?a:b;
    const connected=!!c.connected_vehicle&&!!c.charging_tag_name&&h.states[c.connected_vehicle]?.state===c.charging_tag_name;
    const active=this.state("charging_status")?.state==="InProgress";
    const metric=(key,unit,scale=1)=>{if(!c[key])return "–";if(!connected)return "0.0 "+unit;const n=parseFloat(h.states[c[key]]?.state);return Number.isFinite(n)?(n/scale).toFixed(1)+" "+unit:"–";};
    const soc=parseFloat(this.state("high_voltage_battery_state_of_charge")?.state);
    const image=this.state("vehicle","image")?.attributes.entity_picture;
    const item=(icon,value)=>'<span class="metric">'+this.icon(icon)+'<span>'+this.esc(value)+'</span></span>';
    const template=document.createElement("template");
    template.innerHTML='<style>:host{display:block}ha-card{height:250px;position:relative;overflow:hidden;color:var(--primary-text-color);background:var(--card-background-color);box-sizing:border-box}.hero{position:absolute;top:10px;left:10px;width:calc(100% - 20px);height:calc(100% - 64px);object-fit:contain;object-position:center bottom;pointer-events:none}.footer{position:absolute;bottom:10px;left:10px;right:10px;min-height:44px;padding:8px;box-sizing:border-box;border-radius:12px;background:color-mix(in srgb,var(--secondary-background-color) 85%,transparent);display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;font-size:12px}.metric{display:inline-flex;align-items:center;gap:3px;white-space:nowrap}.metric ha-icon{--mdc-icon-size:16px}.active .metric:first-child{color:var(--success-color,#39936b)}ha-card[role=link]{cursor:pointer}</style><ha-card '+(c.navigation_path?'role="link" tabindex="0"':'')+'>'+(image?'<img class="hero" alt="" src="'+this.esc(this.vehiclePicture(image))+'">':'')+'<div class="footer'+(active?' active':'')+'">'+item("flash",t("Laden: ","Charging: ")+(active?t("Ja","Yes"):t("Nee","No")))+item("ev-plug-type2",metric("charging_power","kW",1000))+item("battery-charging",t("Sessie: ","Session: ")+metric("session_energy","kWh"))+item("current-ac",metric("charging_current","A"))+item("battery",Number.isFinite(soc)?soc.toFixed(0)+"%":"–")+'</div></ha-card>';
    this.reconcile(this.shadowRoot,template.content,false);
    const card=this.shadowRoot.querySelector("ha-card");
    const navigate=()=>{if(c.navigation_path){history.pushState(null,"",c.navigation_path);window.dispatchEvent(new CustomEvent("location-changed",{detail:{replace:false}}));}};
    card.onclick=navigate;card.onkeydown=e=>{if(c.navigation_path&&(e.key==="Enter"||e.key===" ")){e.preventDefault();navigate();}};
  }
}
class StellantisBridgeQuickCardEditor extends StellantisVehicleCardEditor {
  render(){
    if(!this._hass||!this.config)return;
    super.render();
    const nl=(this._hass.language||"").startsWith("nl");
    const fields=[["connected_vehicle","Aangesloten voertuig","Connected vehicle"],["charging_tag_name","Laadtagnaam","Charging tag name"],["charging_power","Laadvermogen (W)","Charging power (W)"],["session_energy","Sessie-energie (kWh)","Session energy (kWh)"],["charging_current","Laadstroom (A)","Charging current (A)"],["navigation_path","Navigatiepad","Navigation path"]];
    this._fields??=new Map();
    for(const [key,a,b] of fields){
      const entity=!["charging_tag_name","navigation_path"].includes(key);
      if(!this._fields.has(key)){
        const label=document.createElement("label");label.style.cssText="display:block;margin-top:12px";
        const caption=document.createElement("span");label.append(caption);
        const input=document.createElement(entity?"ha-entity-picker":"input");
        input.style.width="100%";
        if(!entity){input.type="text";input.style.cssText="display:block;width:100%;box-sizing:border-box;padding:12px;background:var(--secondary-background-color);color:var(--primary-text-color);border:1px solid var(--divider-color);border-radius:4px;font:inherit";}
        if(entity)input.includeDomains=["sensor","input_select","input_text"];
        const change=e=>{const value=entity?e.detail?.value:input.value;if(typeof value!=="string"||value===(this.config[key]||""))return;this.config={...this.config,[key]:value};this.dispatchEvent(new CustomEvent("config-changed",{detail:{config:this.config},bubbles:true,composed:true}));};
        input.addEventListener(entity?"value-changed":"change",change);label.append(input);this.append(label);
        this._fields.set(key,{input,caption,configuredValue:undefined});
      }
      const field=this._fields.get(key);
      if(field.caption.textContent!==(nl?a:b))field.caption.textContent=nl?a:b;
      const value=this.config[key]||"";
      if(field.configuredValue!==value){field.configuredValue=value;if(field.input.value!==value)field.input.value=value;}
      if(entity)field.input.hass=this._hass;
    }
  }
}
if(!customElements.get("stellantis-bridge-quick-card"))customElements.define("stellantis-bridge-quick-card",StellantisBridgeQuickCard);
if(!customElements.get("stellantis-bridge-quick-card-editor"))customElements.define("stellantis-bridge-quick-card-editor",StellantisBridgeQuickCardEditor);
if(!window.customCards.some(c=>c.type==="stellantis-bridge-quick-card"))window.customCards.push({type:"stellantis-bridge-quick-card",name:"Stellantis Bridge Quick Card",description:"Compact vehicle and charging status",preview:true});
