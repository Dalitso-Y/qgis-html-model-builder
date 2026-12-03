'use strict';
// Embedded scene data allow opening index.html using the local file:// scheme.
(function loadScene(){
 const container=document.getElementById('viewer');
 const embedded=document.getElementById('scene-data');
 if(embedded){
   try {createApp(JSON.parse(embedded.textContent));}
   catch(e){console.error(e);container.textContent='Scene loading failed: '+e.message;}
   return;
 }
 container.textContent='Scene data are missing. Export the model again.';
})();
function createApp(m){
 const plot=document.getElementById('viewer'),groups=[],lookup=new Map();
 let traces=[];
 const x=m.terrain.x,y=m.terrain.y,z=m.terrain.z;
 const xmin=Math.min(...x),xmax=Math.max(...x),ymin=Math.min(...y),ymax=Math.max(...y);
 const zflat=z.flat(),minz=Math.min(...zflat),maxz=Math.max(...zflat),zm=(minz+maxz)/2;
 let exaggeration=m.vertical_exaggeration;
 const mapz=v=>zm+(v-zm)*exaggeration;
 const surface=z.map(row=>row.map(mapz));
 traces.push({type:'surface',name:'Terrain',x,y,z:surface,colorscale:[[0,'#387b69'],[.3,'#89aa74'],[.6,'#c8c19a'],[1,'#92724d']],showscale:false,hoverinfo:'skip',lighting:{ambient:.65,diffuse:.8},visible:true});
 const makeLegend=(type,col,symbol)=>{
  const p=type==='point';
  if(p){
   const shape=symbol==='diamond'?'<polygon points="12,1 19,6 12,11 5,6"':'<circle cx="12" cy="6" r="4"';
   return `<svg class="swatch" viewBox="0 0 24 12">${shape} fill="${col}" /></svg>`;
  }
  const pattern=(symbol==='dotted'||symbol==='dot')?'2 3':(symbol==='dashed'||symbol==='dash')?'5 3':'none';
  if(type==='polygon')return `<svg class="swatch" viewBox="0 0 24 12"><polygon points="3,2 20,2 21,10 4,10" fill="${col}" fill-opacity=".10" stroke="${col}" stroke-width="2" stroke-dasharray="${pattern}"/></svg>`;
  return `<svg class="swatch" viewBox="0 0 24 12"><line x1="1" y1="6" x2="23" y2="6" stroke="${col}" stroke-width="3" stroke-dasharray="${pattern}"/></svg>`;
 };
 // Plotly scatter3d has no dash option. Generate actual visible fragments in
 // projected XY units (local kilometres), preserving the 3D Z interpolation.
 function styledPaths(paths,symbol){
  const xa=[],ya=[],za=[];
  const isDash=['dashed','dash','dotted','dot'].includes(symbol);
  if(!isDash){
   for(const path of paths){for(const p of path){xa.push(p[0]);ya.push(p[1]);za.push(mapz(p[2]));}xa.push(null);ya.push(null);za.push(null);}
   return {xa,ya,za};
  }
  const pattern=(symbol==='dotted'||symbol==='dot')?[.055,.12]:[.36,.22];
  const appendPoint=p=>{xa.push(p[0]);ya.push(p[1]);za.push(mapz(p[2]));};
  for(const path of paths){
   let stage=0,remaining=pattern[0];
   for(let k=1;k<path.length;k++){
    const p=path[k-1],q=path[k];
    const length=Math.hypot(q[0]-p[0],q[1]-p[1]);
    if(length<1e-10)continue;
    let moved=0;
    while(moved<length-1e-10){
     const take=Math.min(remaining,length-moved);
     if(stage===0){
      const interp=t=>p.map((v,index)=>v+(q[index]-v)*t);
      appendPoint(interp(moved/length));appendPoint(interp((moved+take)/length));
      xa.push(null);ya.push(null);za.push(null);
     }
     remaining-=take;moved+=take;
     if(remaining<=1e-8){stage=1-stage;remaining=pattern[stage];}
    }
   }
  }
  return {xa,ya,za};
 }
 for(const layer of m.layers){
   const color=/^#[0-9a-fA-F]{6}$/.test(layer.style.color||'')?layer.style.color:'#256994', symbol=layer.style.symbol||'circle',inds=[];
   for(const feat of layer.features){
     let t;
     if(layer.geometry==='point'){
       t={type:'scatter3d',mode:'markers',x:feat.geometry.map(q=>q[0]),y:feat.geometry.map(q=>q[1]),z:feat.geometry.map(q=>mapz(q[2])),marker:{size:6,color,symbol:['circle','diamond'].includes(symbol)?symbol:'circle'},name:layer.name,hovertext:feat.name,hoverinfo:'text'};
     } else {
       const {xa,ya,za}=styledPaths(feat.geometry,symbol);
       t={type:'scatter3d',mode:'lines',x:xa,y:ya,z:za,line:{color,width:layer.geometry==='polygon'?5:3},name:layer.name,hovertext:feat.name,hoverinfo:'text'};
     }
     t.showlegend=false;t.meta={layer:layer.name,name:feat.name,properties:feat.properties};inds.push(traces.length);traces.push(t);
     if(!lookup.has(feat.name.toLowerCase()))lookup.set(feat.name.toLowerCase(),{feat,layer,index:traces.length-1});
   }
   groups.push({layer,inds});
 }
 const layout={margin:{l:0,r:0,t:0,b:0},paper_bgcolor:m.theme==='dark'?'#12191e':'#f6f8f8',showlegend:false,
 scene:{bgcolor:m.theme==='dark'?'#12191e':'#f6f8f8',xaxis:{visible:false,range:[xmin,xmax],showspikes:false},yaxis:{visible:false,range:[ymin,ymax],showspikes:false},zaxis:{visible:false,showspikes:false},aspectmode:'manual',aspectratio:{x:1,y:(ymax-ymin)/(xmax-xmin),z:Math.max(.00001,(maxz-minz)*m.vertical_exaggeration/((xmax-xmin)*1000))},camera:{eye:{x:1.5,y:-1.7,z:1.2}}}};
 Plotly.newPlot(plot,traces,layout,{responsive:true,displaylogo:false,modeBarButtonsToRemove:['resetCameraDefault3d','resetCameraLastSave3d','toImage']}).then(()=>{
   plot.on('plotly_click',ev=>{const d=ev?.points?.[0]?.data?.meta;if(d)show(d)});
   const updateNorth=()=>{
     const camera=plot.layout?.scene?.camera;
     if(camera?.eye){const a=Math.atan2(camera.eye.x,-camera.eye.y)*180/Math.PI;document.getElementById('north-arrow').style.transform=`rotate(${a}deg)`;}
   };
   plot.on('plotly_relayout',updateNorth);
   updateNorth();
 });
 const metrics=document.getElementById('metrics');const total=m.layers.reduce((n,l)=>n+l.count,0);
 (m.metrics?.length ? m.metrics.map(item=>[item.value,item.label]) : [[m.layers.length,'Layers'],[total,'Features'],[maxz.toFixed(0)+' m','Maximum elevation'],[minz.toFixed(0)+' m','Minimum elevation']]).forEach(([n,label])=>{const c=document.createElement('div');c.className='kpi';const strong=document.createElement('strong');strong.textContent=n;const small=document.createElement('small');small.textContent=label;c.append(strong,small);metrics.append(c)});
 const layersUI=document.getElementById('layers'),legend=document.getElementById('legend');
 groups.forEach(g=>{
    const label=document.createElement('label');label.className='layer';const input=document.createElement('input');input.type='checkbox';input.checked=true;input.addEventListener('change',()=>{if(g.inds.length)Plotly.restyle(plot,{visible:input.checked},g.inds)});label.append(input,document.createTextNode(g.layer.name));layersUI.append(label);
    const li=document.createElement('div');li.className='legend-item';li.innerHTML=makeLegend(g.layer.geometry,/^#[0-9a-f]{6}$/i.test(g.layer.style.color)?g.layer.style.color:'#256994',g.layer.style.symbol||'solid');const t=document.createElement('span');t.textContent=g.layer.name;li.append(t);legend.append(li);
 });
 function show(d){const panel=document.getElementById('details');panel.textContent='';const h=document.createElement('h3');h.textContent=d.name;panel.append(h);const tag=document.createElement('p');tag.textContent=d.layer;panel.append(tag);const dl=document.createElement('dl');for(const [k,v] of Object.entries(d.properties||{})){const dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=k;dd.textContent=String(v);dl.append(dt,dd)}panel.append(dl)}
 function search(){const q=document.getElementById('search').value.trim().toLowerCase();if(!q)return;const match=lookup.get(q)||[...lookup.entries()].find(([k])=>k.includes(q))?.[1];if(!match){document.getElementById('details').textContent='No matching feature found.';return;}show({name:match.feat.name,layer:match.layer.name,properties:match.feat.properties});const f=match.feat;const loc=match.layer.geometry==='point'?f.geometry[0]:f.geometry[0][0];if(loc)Plotly.relayout(plot,{'scene.xaxis.range':[loc[0]-(xmax-xmin)*.15,loc[0]+(xmax-xmin)*.15],'scene.yaxis.range':[loc[1]-(ymax-ymin)*.15,loc[1]+(ymax-ymin)*.15]})}
 document.getElementById('find').onclick=search;document.getElementById('search').addEventListener('keydown',e=>{if(e.key==='Enter')search()});
 document.getElementById('full').onclick=()=>{if(document.fullscreenElement)document.exitFullscreen();else document.getElementById('app').requestFullscreen?.()};

 document.getElementById('terrain-toggle').onchange=e=>Plotly.restyle(plot,{visible:e.target.checked},[0]);
 const height=document.getElementById('height'), heightValue=document.getElementById('height-value');
 height.value=exaggeration; heightValue.textContent=exaggeration+'×';
 height.onchange=()=>{
   const previous=exaggeration;exaggeration=Number(height.value);heightValue.textContent=exaggeration+'×';
   const updated=plot.data.map(t=>t.type==='surface'?t.z.map(row=>row.map(v=>zm+(v-zm)/previous*exaggeration)):t.z.map(v=>v===null?null:zm+(v-zm)/previous*exaggeration));
   Plotly.restyle(plot,{z:updated});
   Plotly.relayout(plot,{'scene.aspectratio.z':Math.max(.00001,(maxz-minz)*exaggeration/((xmax-xmin)*1000))});
 };
 document.getElementById('capture').onclick=()=>Plotly.downloadImage(plot,{format:'png',filename:'terrain-view',width:1600,height:1000});
 document.getElementById('provenance').textContent='Terrain: '+m.terrain.method+' | CRS: '+m.crs+'. Data should be verified before engineering or regulatory use.';
}
