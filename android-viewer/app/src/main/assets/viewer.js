(() => {
  'use strict';

  const $ = id => document.getElementById(id);
  const MAX_CHART_POINTS = 10000;
  const MAX_TABLE_ROWS = 320;
  const COLORS = ['#4de3ff','#ffb55a','#7d94ff','#62dfa0','#ff6f7d','#d58aff','#f3e66d','#8cd8c8'];
  const state = {
    manifest: [], datasets: [], primary: null, report: '', activeView: 'overview',
    selected: new Set(), viewStart: 0, viewEnd: 1, pointers: new Map(), dragStart: null,
    processing: false
  };

  const channelDefs = [
    {key:'time', label:'Time', unit:'s', aliases:['elapsed s','time s','time','device time']},
    {key:'rpm', label:'Engine RPM', unit:'rpm', aliases:['rpm fic','engine speed','engine rpm rpm','rpm ecu','engine rpm']},
    {key:'afr', label:'AFR', unit:'AFR', aliases:['afr','air fuel ratio']},
    {key:'map', label:'MAP', unit:'psia', aliases:['map psia']},
    {key:'throttle', label:'Throttle', unit:'%', aliases:['throttle','relative tps','throttle position manifold','throttle position manifold percent']},
    {key:'fuel_trim', label:'FIC fuel trim', unit:'%', aliases:['fic fuel trim','fuel trim']},
    {key:'ignition_trim', label:'Ignition trim', unit:'°', aliases:['ignition trim']},
    {key:'ltft', label:'LTFT', unit:'%', aliases:['ltft','fuel trim bank 1 long term']},
    {key:'stft', label:'STFT', unit:'%', aliases:['stft','fuel trim bank 1 short term']},
    {key:'maf_in', label:'MAF in', unit:'V', aliases:['maf in']},
    {key:'maf_out', label:'MAF out', unit:'V', aliases:['maf out']},
    {key:'maf_gps', label:'MAF flow', unit:'g/s', aliases:['maf gps','mass air flow rate']},
    {key:'battery', label:'Battery', unit:'V', aliases:['battery v','battery']},
    {key:'speed', label:'Speed', unit:'m/s', aliases:['speed mps','gps speed meters second']},
    {key:'timing', label:'Timing advance', unit:'°', aliases:['timing deg','timing advance']},
    {key:'coolant', label:'Coolant', unit:'°F', aliases:['engine coolant temperature']},
    {key:'iat', label:'Intake air temp', unit:'°F', aliases:['intake air temperature','intake temperature','iat']},
    {key:'knock', label:'Knock feedback', unit:'', aliases:['knock feedback','knock retard','knock sensor']},
    {key:'o2_1', label:'O₂ bank 1', unit:'V', aliases:['o2 bank1','o2 bank 1','oxygen sensor bank 1']},
    {key:'load', label:'Engine load', unit:'%', aliases:['engine load percent','engine load absolute','engine load']}
  ];
  const defByKey = Object.fromEntries(channelDefs.map(d => [d.key, d]));
  const { normalize, mapHeaders, parseRow, countChar, numeric, parseDeviceTime } = window.Fic6ParserCore;

  function nativeAvailable() { return typeof window.Fic6Native !== 'undefined'; }
  function openFiles() {
    if (nativeAvailable()) window.Fic6Native.openFiles();
    else toast('Run this page inside the Android app.');
  }
  $('openButton').onclick = openFiles;
  $('emptyOpenButton').onclick = openFiles;
  $('clearButton').onclick = () => { if (nativeAvailable()) window.Fic6Native.clearFiles(); };

  document.querySelectorAll('.tabs button').forEach(button => {
    button.onclick = () => showView(button.dataset.view);
  });
  function showView(name) {
    state.activeView = name;
    document.querySelectorAll('.tabs button').forEach(b => b.classList.toggle('active', b.dataset.view === name));
    document.querySelectorAll('.view').forEach(view => view.hidden = view.id !== name);
    $('emptyState').hidden = !!state.primary || state.processing;
    if (name === 'chart') requestAnimationFrame(() => { sizeCanvas(); drawChart(); });
    return true;
  }

  window.FIC6Viewer = {
    onNativeFilesChanged(raw) {
      try { loadManifest(JSON.parse(raw || '[]')); }
      catch (error) { fail('Could not read the import manifest', error); }
    },
    back() {
      if (state.activeView !== 'overview' && state.primary) { showView('overview'); return true; }
      return false;
    }
  };

  async function loadManifest(manifest) {
    state.manifest = manifest;
    renderFiles();
    $('clearButton').hidden = manifest.length === 0;
    if (!manifest.length) {
      state.datasets = []; state.primary = null; state.report = ''; state.processing = false;
      $('loadingState').hidden = true; $('emptyState').hidden = false;
      document.querySelectorAll('.view').forEach(v => v.hidden = true);
      $('sessionLabel').textContent = 'OFFLINE COMPANION';
      return;
    }
    if (state.processing) return;
    state.processing = true;
    $('emptyState').hidden = true; $('loadingState').hidden = false;
    document.querySelectorAll('.view').forEach(v => v.hidden = true);
    setProgress(2, 'Inspecting files…');
    try {
      const candidates = manifest.filter(f => ['fused','fic6','torque','data'].includes(f.kind));
      const ordered = candidates.sort((a,b) => rankFile(a) - rankFile(b));
      const datasets = [];
      for (let i = 0; i < Math.min(ordered.length, 4); i++) {
        setProgress(5 + 74 * (i / Math.max(1, Math.min(ordered.length,4))), `Reading ${ordered[i].name}…`);
        const dataset = await parseTimeline(ordered[i], p => setProgress(5 + 74 * ((i + p) / Math.max(1, Math.min(ordered.length,4))), `Reading ${ordered[i].name}…`));
        if (dataset && dataset.channels.length >= 2 && dataset.totalRows > 1) datasets.push(dataset);
      }
      state.report = '';
      const reportFile = manifest.find(f => f.name.toLowerCase() === 'analysis_report.md')
        || manifest.find(f => f.kind === 'report' && f.size <= 1024 * 1024);
      if (reportFile) state.report = await readWholeText(reportFile, 1024 * 1024);
      if (!datasets.length) throw new Error('No time-series columns were recognized. Open an FIC6 TXT, Torque CSV, or fused_native_rate.csv.');
      state.datasets = datasets;
      state.primary = datasets[0];
      state.selected = new Set(defaultChannels(state.primary));
      state.viewStart = state.primary.times[0] || 0;
      state.viewEnd = state.primary.times[state.primary.times.length - 1] || 1;
      setProgress(96, 'Rendering session…');
      renderAll();
      state.processing = false; $('loadingState').hidden = true;
      showView('overview');
    } catch (error) {
      state.processing = false; $('loadingState').hidden = true; $('emptyState').hidden = false;
      fail('This selection could not be displayed', error);
    }
  }

  function rankFile(file) {
    if (file.kind === 'fused') return 0;
    if (file.kind === 'fic6') return 1;
    if (file.kind === 'torque') return 2;
    return 3;
  }

  async function parseTimeline(file, progress) {
    const dataset = {
      file, headers:[], headerKeys:[], delimiter:',', channels:[], series:{}, stats:{}, times:[],
      tableRows:[], totalRows:0, sampledRows:0, keepEvery:1, timeStart:null, kind:file.kind
    };
    let first = true;
    await streamLines(file, line => {
      if (first) {
        first = false;
        line = line.replace(/^\uFEFF/, '');
        dataset.delimiter = countChar(line, '\t') > countChar(line, ',') ? '\t' : ',';
        dataset.headers = parseRow(line, dataset.delimiter);
        dataset.headerKeys = mapHeaders(dataset.headers, file.kind, channelDefs);
        dataset.channels = [...new Set(dataset.headerKeys.filter(Boolean))].filter(k => k !== 'time');
        for (const key of dataset.channels) {
          dataset.series[key] = [];
          dataset.stats[key] = {count:0, min:Infinity, max:-Infinity, sum:0, samples:[]};
        }
        return;
      }
      if (!line.trim()) return;
      const values = parseRow(line, dataset.delimiter);
      dataset.totalRows++;
      const row = {};
      dataset.headerKeys.forEach((key, index) => { if (key && row[key] == null) row[key] = values[index]; });
      let time = numeric(row.time);
      if (!Number.isFinite(time)) {
        const stamp = parseDeviceTime(row.time);
        if (Number.isFinite(stamp)) {
          if (dataset.timeStart == null) dataset.timeStart = stamp;
          time = (stamp - dataset.timeStart) / 1000;
        }
      }
      if (!Number.isFinite(time)) time = dataset.totalRows - 1;
      for (const key of dataset.channels) updateStats(dataset.stats[key], numeric(row[key]));

      if ((dataset.totalRows - 1) % dataset.keepEvery === 0) {
        dataset.times.push(time);
        for (const key of dataset.channels) {
          const value = numeric(row[key]);
          dataset.series[key].push(Number.isFinite(value) ? value : null);
        }
        dataset.sampledRows++;
        if (dataset.times.length > MAX_CHART_POINTS) thinDataset(dataset);
      }
      if (dataset.tableRows.length < MAX_TABLE_ROWS) {
        dataset.tableRows.push(values);
      } else if (dataset.totalRows % Math.ceil(dataset.totalRows / MAX_TABLE_ROWS) === 0) {
        dataset.tableRows[(dataset.totalRows / Math.ceil(dataset.totalRows / MAX_TABLE_ROWS)) % MAX_TABLE_ROWS | 0] = values;
      }
    }, progress);
    if (first || !dataset.headers.length) return null;
    finalizeStats(dataset.stats);
    return dataset;
  }

  function updateStats(stat, value) {
    if (!Number.isFinite(value)) return;
    stat.count++; stat.min=Math.min(stat.min,value); stat.max=Math.max(stat.max,value); stat.sum+=value;
    if (stat.samples.length < 16000) stat.samples.push(value);
    else if (stat.count % 4 === 0) stat.samples[(stat.count / 4) % 16000 | 0]=value;
  }
  function finalizeStats(stats) {
    Object.values(stats).forEach(stat => {
      stat.mean=stat.count ? stat.sum/stat.count : NaN;
      stat.samples.sort((a,b)=>a-b);
      stat.p10=quantile(stat.samples,.10); stat.median=quantile(stat.samples,.50); stat.p90=quantile(stat.samples,.90);
    });
  }
  function quantile(sorted, q) {
    if (!sorted.length) return NaN;
    const pos=(sorted.length-1)*q, base=Math.floor(pos), rest=pos-base;
    return sorted[base+1] == null ? sorted[base] : sorted[base]+rest*(sorted[base+1]-sorted[base]);
  }
  function thinDataset(dataset) {
    dataset.times=dataset.times.filter((_,i)=>i%2===0);
    for (const key of dataset.channels) dataset.series[key]=dataset.series[key].filter((_,i)=>i%2===0);
    dataset.keepEvery*=2;
  }

  async function streamLines(file, lineCallback, progressCallback) {
    const decoder=new TextDecoder('utf-8'); let offset=0, carry='', chunkSize=384*1024;
    while (file.size < 0 || offset < file.size) {
      const encoded=window.Fic6Native.readChunkBase64(file.id, offset, chunkSize);
      if (encoded.startsWith('!ERROR!')) throw new Error(encoded.slice(7));
      if (!encoded) break;
      const binary=atob(encoded), bytes=new Uint8Array(binary.length);
      for(let i=0;i<binary.length;i++) bytes[i]=binary.charCodeAt(i);
      offset+=bytes.length;
      const text=carry+decoder.decode(bytes,{stream:true});
      const lines=text.split(/\r?\n/); carry=lines.pop() || '';
      for (const line of lines) lineCallback(line);
      progressCallback?.(file.size > 0 ? Math.min(1,offset/file.size) : 0.5);
      await nextFrame();
      if (bytes.length < chunkSize) break;
    }
    carry += decoder.decode(); if (carry) lineCallback(carry);
  }
  async function readWholeText(file, limit) {
    if (file.size > limit) return 'Report omitted on mobile because it exceeds the bounded text limit.';
    const parts=[]; await streamLines(file,line=>parts.push(line),null); return parts.join('\n');
  }
  function nextFrame(){return new Promise(resolve=>setTimeout(resolve,0));}

  function renderAll() {
    const d=state.primary;
    $('sessionLabel').textContent=(d.kind==='fused'?'PROCESSED SESSION':'MOBILE QUICK VIEW')+' · '+formatBytes(d.file.size);
    const processed=d.kind==='fused';
    $('analysisBadge').textContent=processed?'DESKTOP-ALIGNED':'QUICK ANALYSIS';
    $('analysisBadge').classList.toggle('quick',!processed);
    $('analysisNote').textContent=processed
      ? 'Using synchronized output created by FIC6 Log Studio.'
      : 'Descriptive on-device review; raw datasets are not clock-paired or used to prescribe map changes.';
    renderMetrics(); renderCoverage(); renderConfidence(); renderReport(); renderDatasetSelect(); renderChannelChips(); renderTable(); renderFiles();
    requestAnimationFrame(()=>{sizeCanvas();drawChart();});
  }

  function renderMetrics() {
    const d=state.primary, duration=Math.max(0,(d.times.at(-1)||0)-(d.times[0]||0));
    const cards=[
      ['Duration',formatDuration(duration),'captured timeline'],
      ['Source rows',compact(d.totalRows),`charted ${compact(d.times.length)}`]
    ];
    if (d.stats.rpm) cards.push(['Peak RPM',format(d.stats.rpm.max,0),'sample maximum']);
    if (d.stats.afr) {
      cards.push(['AFR median',format(d.stats.afr.median,2),'middle sampled value']);
      cards.push(['AFR P10',format(d.stats.afr.p10,2),'richer sampled tail']);
      cards.push(['AFR P90',format(d.stats.afr.p90,2),'leaner sampled tail']);
    }
    if (d.stats.ltft) cards.push(['LTFT median',format(d.stats.ltft.median,2)+'%','not a commanded correction']);
    if (d.stats.stft) cards.push(['STFT median',format(d.stats.stft.median,2)+'%','short-term response']);
    if (d.stats.map) cards.push(['Peak MAP',format(d.stats.map.max,2)+' psia','absolute pressure']);
    $('metricGrid').innerHTML=cards.slice(0,8).map(c=>`<div class="metric"><label>${escapeHtml(c[0])}</label><strong>${escapeHtml(c[1])}</strong><small>${escapeHtml(c[2])}</small></div>`).join('');
  }
  function renderCoverage() {
    const d=state.primary, rows=Math.max(1,d.totalRows), items=[];
    for (const key of ['rpm','afr','map','throttle','ltft','stft','timing','iat','knock']) {
      const stat=d.stats[key]; if(!stat) continue;
      items.push([defByKey[key].label,Math.min(100,100*stat.count/rows),`${compact(stat.count)} values`]);
    }
    $('coverageList').innerHTML=items.map(i=>`<div class="coverage"><label>${escapeHtml(i[0])}</label><div class="bar"><i style="width:${i[1].toFixed(1)}%"></i></div><small>${escapeHtml(i[2])}</small></div>`).join('') || '<p class="muted">No recognized coverage channels.</p>';
  }
  function renderConfidence() {
    const processed=state.primary.kind==='fused', other=state.datasets.length-1;
    const paragraphs=processed ? [
      'This is the preferred mobile input: the desktop analyzer has already synchronized the FIC6 and ECU timelines and derived their shared context.',
      'The viewer preserves the data and report; it deliberately does not recreate the desktop recommendation engine or modify maps.'
    ] : [
      'Raw log values are useful for spotting shape, range, and repeatable events. They are not enough by themselves to identify the exact editable cell.',
      other?`${other} additional raw timeline${other===1?' was':'s were'} recognized, but is kept separate because mobile quick view does not guess inter-device clock offsets.`:'For paired interpretation, process the drive in the desktop app and reopen its fused output here.'
    ];
    $('confidenceText').innerHTML=paragraphs.map(p=>`<p>${escapeHtml(p)}</p>`).join('');
  }
  function renderReport() {
    $('reportPanel').hidden=!state.report; $('reportText').textContent=state.report;
  }

  function defaultChannels(dataset) {
    const preferred=['rpm','afr','map','throttle','ltft','stft'];
    const present=preferred.filter(k=>dataset.series[k]);
    return present.slice(0,4).length ? present.slice(0,4) : dataset.channels.slice(0,4);
  }
  function renderDatasetSelect() {
    const select=$('datasetSelect');
    select.hidden=state.datasets.length<2;
    select.innerHTML=state.datasets.map((dataset,index)=>`<option value="${index}" ${dataset===state.primary?'selected':''}>${escapeHtml(dataset.file.name)}</option>`).join('');
  }
  $('datasetSelect').onchange=()=>{
    const dataset=state.datasets[+$('datasetSelect').value];
    if(!dataset||dataset===state.primary)return;
    state.primary=dataset;
    state.selected=new Set(defaultChannels(dataset));
    state.viewStart=dataset.times[0]||0;
    state.viewEnd=dataset.times.at(-1)||1;
    $('chartTooltip').hidden=true;
    renderAll();
    showView('chart');
  };
  function renderChannelChips() {
    $('channelChips').innerHTML=state.primary.channels.map((key,index)=>{
      const def=defByKey[key]||{label:key}; const color=channelColor(key,index);
      return `<button class="chip ${state.selected.has(key)?'on':''}" data-key="${escapeHtml(key)}" style="--chip:${color}"><i></i>${escapeHtml(def.label)}</button>`;
    }).join('');
    document.querySelectorAll('.chip').forEach(chip=>chip.onclick=()=>{
      const key=chip.dataset.key;
      if(state.selected.has(key)) { if(state.selected.size>1) state.selected.delete(key); }
      else if(state.selected.size<6) state.selected.add(key); else toast('Show up to six channels at once.');
      renderChannelChips(); drawChart();
    });
    renderLegend();
  }
  function renderLegend(){
    $('chartLegend').innerHTML=[...state.selected].map((key,index)=>`<span style="--c:${channelColor(key,state.primary.channels.indexOf(key))}">${escapeHtml((defByKey[key]?.label||key)+' · autoscaled')}</span>`).join('');
  }

  function renderTable() {
    const d=state.primary;
    $('tableNote').textContent=`A bounded ${d.tableRows.length}-row inspection sample from ${compact(d.totalRows)} source rows. Use the desktop CSV for complete row-level work.`;
    $('dataHead').innerHTML='<tr>'+d.headers.map((h,i)=>`<th data-column="${i}">${escapeHtml(h)}</th>`).join('')+'</tr>';
    filterTable();
  }
  $('tableSearch').addEventListener('input',filterTable);
  function filterTable() {
    if(!state.primary)return;
    const query=$('tableSearch').value.trim().toLowerCase();
    const headers=state.primary.headers;
    let columns=headers.map((_,i)=>i);
    if(query) {
      const matched=headers.map((h,i)=>normalize(h).includes(normalize(query))?i:-1).filter(i=>i>=0);
      if(matched.length) columns=matched;
    }
    $('dataHead').innerHTML='<tr>'+columns.map(i=>`<th>${escapeHtml(headers[i])}</th>`).join('')+'</tr>';
    const rows=state.primary.tableRows.filter(row=>!query || columns.some(i=>String(row[i]??'').toLowerCase().includes(query)) || headers.some(h=>h.toLowerCase().includes(query))).slice(0,MAX_TABLE_ROWS);
    $('dataBody').innerHTML=rows.map(row=>'<tr>'+columns.map(i=>`<td>${escapeHtml(trimCell(row[i]))}</td>`).join('')+'</tr>').join('');
  }
  function renderFiles() {
    $('fileList').innerHTML=state.manifest.map(file=>`<article class="panel file-card"><div class="file-icon">${escapeHtml(ext(file.name))}</div><div><strong title="${escapeHtml(file.name)}">${escapeHtml(file.name)}</strong><small>${formatBytes(file.size)}</small></div><span class="file-kind">${escapeHtml(file.kind.toUpperCase())}</span></article>`).join('');
  }

  const canvas=$('driveCanvas'), ctx=canvas.getContext('2d');
  function sizeCanvas(){
    const rect=canvas.getBoundingClientRect(), ratio=Math.min(2,window.devicePixelRatio||1);
    const width=Math.max(1,Math.round(rect.width*ratio)),height=Math.max(1,Math.round(rect.height*ratio));
    if(canvas.width!==width||canvas.height!==height){canvas.width=width;canvas.height=height;} ctx.setTransform(ratio,0,0,ratio,0,0);
  }
  window.addEventListener('resize',()=>{sizeCanvas();drawChart();});
  function drawChart(cursorTime=null) {
    if(!state.primary||$('chart').hidden)return;
    const d=state.primary, rect=canvas.getBoundingClientRect(),w=rect.width,h=rect.height;
    ctx.clearRect(0,0,w,h); const pad={l:46,r:15,t:16,b:30},pw=w-pad.l-pad.r,ph=h-pad.t-pad.b;
    ctx.strokeStyle='#193040';ctx.lineWidth=1;ctx.fillStyle='#7790a1';ctx.font='10px sans-serif';
    for(let i=0;i<=5;i++){const y=pad.t+ph*i/5;ctx.beginPath();ctx.moveTo(pad.l,y);ctx.lineTo(w-pad.r,y);ctx.stroke();}
    for(let i=0;i<=6;i++){const x=pad.l+pw*i/6;ctx.beginPath();ctx.moveTo(x,pad.t);ctx.lineTo(x,h-pad.b);ctx.stroke();const t=state.viewStart+(state.viewEnd-state.viewStart)*i/6;ctx.fillText(formatTime(t),Math.max(2,x-16),h-10);}
    const start=lowerBound(d.times,state.viewStart),end=Math.min(d.times.length,lowerBound(d.times,state.viewEnd)+1);
    [...state.selected].forEach(key=>{
      const values=d.series[key];if(!values)return;
      let min=Infinity,max=-Infinity;
      for(let i=start;i<end;i++){const v=values[i];if(v!=null){min=Math.min(min,v);max=Math.max(max,v);}}
      if(!Number.isFinite(min))return;if(max===min){max+=1;min-=1;} const margin=(max-min)*.05;min-=margin;max+=margin;
      ctx.strokeStyle=channelColor(key,d.channels.indexOf(key));ctx.lineWidth=1.65;ctx.beginPath();let pen=false;
      for(let i=start;i<end;i++){const v=values[i];if(v==null){pen=false;continue;}const x=pad.l+(d.times[i]-state.viewStart)/(state.viewEnd-state.viewStart)*pw;const y=pad.t+(1-(v-min)/(max-min))*ph;if(!pen){ctx.moveTo(x,y);pen=true;}else ctx.lineTo(x,y);}
      ctx.stroke();
    });
    if(cursorTime!=null){const x=pad.l+(cursorTime-state.viewStart)/(state.viewEnd-state.viewStart)*pw;ctx.strokeStyle='#f4fbff';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(x,pad.t);ctx.lineTo(x,h-pad.b);ctx.stroke();}
  }
  function channelColor(key,index){const special={rpm:'#4de3ff',afr:'#ffb55a',map:'#7d94ff',throttle:'#62dfa0',ltft:'#ff6f7d',stft:'#d58aff'};return special[key]||COLORS[(index<0?0:index)%COLORS.length];}
  function lowerBound(array,value){let lo=0,hi=array.length;while(lo<hi){const mid=(lo+hi)>>1;if(array[mid]<value)lo=mid+1;else hi=mid;}return lo;}
  function timeAtX(clientX){const rect=canvas.getBoundingClientRect(),padL=46,padR=15,ratio=Math.max(0,Math.min(1,(clientX-rect.left-padL)/(rect.width-padL-padR)));return state.viewStart+ratio*(state.viewEnd-state.viewStart);}
  canvas.addEventListener('pointerdown',e=>{canvas.setPointerCapture(e.pointerId);state.pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});if(state.pointers.size===1)state.dragStart={x:e.clientX,start:state.viewStart,end:state.viewEnd,moved:false};});
  canvas.addEventListener('pointermove',e=>{
    if(!state.pointers.has(e.pointerId))return;
    const before=[...state.pointers.values()];
    state.pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
    if(state.pointers.size===1&&state.dragStart){const rect=canvas.getBoundingClientRect(),dx=e.clientX-state.dragStart.x;if(Math.abs(dx)>3)state.dragStart.moved=true;const span=state.dragStart.end-state.dragStart.start;setView(state.dragStart.start-dx/rect.width*span,state.dragStart.end-dx/rect.width*span);}
    else if(state.pointers.size===2){const pts=[...state.pointers.values()],oldDist=Math.abs(before[0].x-before[1].x)||1,newDist=Math.abs(pts[0].x-pts[1].x)||1;const factor=Math.max(.7,Math.min(1.3,oldDist/newDist));zoomAt((pts[0].x+pts[1].x)/2,factor);}
  });
  canvas.addEventListener('pointerup',e=>{const wasTap=state.dragStart&&!state.dragStart.moved&&state.pointers.size===1;state.pointers.delete(e.pointerId);if(wasTap)showTooltip(e.clientX,e.clientY);if(!state.pointers.size)state.dragStart=null;});
  canvas.addEventListener('pointercancel',e=>{state.pointers.delete(e.pointerId);if(!state.pointers.size)state.dragStart=null;});
  canvas.addEventListener('wheel',e=>{e.preventDefault();zoomAt(e.clientX,e.deltaY>0?1.22:.82);},{passive:false});
  function zoomAt(clientX,factor){const pivot=timeAtX(clientX),span=(state.viewEnd-state.viewStart)*factor;setView(pivot-(pivot-state.viewStart)*factor,pivot+(state.viewEnd-pivot)*factor,span);}
  function setView(start,end){const d=state.primary,fullStart=d.times[0]||0,fullEnd=d.times.at(-1)||1,minSpan=Math.max(.1,(fullEnd-fullStart)/2000);let span=end-start;if(span<minSpan){const mid=(start+end)/2;start=mid-minSpan/2;end=mid+minSpan/2;span=minSpan;}if(start<fullStart){end+=fullStart-start;start=fullStart;}if(end>fullEnd){start-=end-fullEnd;end=fullEnd;}state.viewStart=Math.max(fullStart,start);state.viewEnd=Math.min(fullEnd,end);$('chartTooltip').hidden=true;drawChart();}
  function showTooltip(clientX,clientY){const d=state.primary,time=timeAtX(clientX),index=Math.min(d.times.length-1,lowerBound(d.times,time));const tip=$('chartTooltip'),rect=canvas.getBoundingClientRect();let html=`<b>${escapeHtml(formatTime(d.times[index]))}</b>`;for(const key of state.selected){const value=d.series[key]?.[index],def=defByKey[key]||{label:key,unit:''};html+=`<div style="color:${channelColor(key,d.channels.indexOf(key))}">${escapeHtml(def.label)}: ${value==null?'—':escapeHtml(format(value,2))} ${escapeHtml(def.unit)}</div>`;}tip.innerHTML=html;tip.hidden=false;tip.style.left=Math.min(rect.width-235,Math.max(5,clientX-rect.left+10))+'px';tip.style.top=Math.min(rect.height-145,Math.max(5,clientY-rect.top-25))+'px';drawChart(d.times[index]);}
  $('resetChart').onclick=()=>{if(!state.primary)return;state.viewStart=state.primary.times[0]||0;state.viewEnd=state.primary.times.at(-1)||1;$('chartTooltip').hidden=true;drawChart();};

  function setProgress(percent,detail){$('progressBar').style.width=Math.max(3,Math.min(100,percent))+'%';$('loadingDetail').textContent=detail;}
  function fail(title,error){console.error(error);$('emptyState').querySelector('h1').textContent=title;$('emptyState').querySelector('p:not(.eyebrow)').textContent=error?.message||String(error);toast(title);}
  function toast(message){const el=$('toast');el.textContent=message;el.hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>el.hidden=true,3000);}
  function escapeHtml(value){return String(value??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
  function format(value,digits=1){return Number.isFinite(value)?value.toLocaleString(undefined,{maximumFractionDigits:digits,minimumFractionDigits:digits}):'—';}
  function compact(value){return Number(value||0).toLocaleString(undefined,{notation:'compact',maximumFractionDigits:1});}
  function formatDuration(seconds){if(!Number.isFinite(seconds))return '—';const m=Math.floor(seconds/60),s=Math.round(seconds%60);return m?`${m}m ${s}s`:`${s}s`;}
  function formatTime(seconds){if(!Number.isFinite(seconds))return '—';const m=Math.floor(seconds/60),s=seconds%60;return m?`${m}:${s.toFixed(s<10?1:0).padStart(s<10?4:2,'0')}`:`${s.toFixed(seconds<10?2:1)}s`;}
  function formatBytes(bytes){if(bytes<0)return 'size unavailable';const units=['B','KB','MB','GB'];let value=bytes,i=0;while(value>=1024&&i<units.length-1){value/=1024;i++;}return `${value.toFixed(i?1:0)} ${units[i]}`;}
  function trimCell(value){const text=String(value??'');return text.length>42?text.slice(0,39)+'…':text;}
  function ext(name){const value=name.split('.').pop()||'FILE';return value.slice(0,4).toUpperCase();}

  if(nativeAvailable()) window.FIC6Viewer.onNativeFilesChanged(window.Fic6Native.getManifest());
})();
