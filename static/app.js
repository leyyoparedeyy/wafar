'use strict';

const dictionary = {
  en: {
    portal:'Field operations portal', daily:'Daily tasks', supervisor:'Supervisor', locked:'Locked', unlocked:'Unlocked', online:'Online', offlineBadge:'Offline', offline:'Offline. Showing the last loaded jobs; changes cannot be saved yet.', fieldTeam:'FIELD TEAM', dayProgress:'Daily progress', engineer:'Engineer', date:'Appointment date', today:'Today', search:'Quick search', searchHint:'Name, host, serial or location', clear:'Clear', operations:'BEYOND2U OPERATIONS', command:'Command centre', commandDesc:'Track assignments and manage deployment lists.', lock:'Lock supervisor', addTask:'+ Add client task', overview:'Overview', sync:'Import / Export', settings:'Settings', status:'Status', source:'Source', allSources:'All sources', manual:'Manual', excel:'Excel', unknown:'Unknown', clearFilters:'Clear filters', tasks:'Client tasks', client:'Client', checklist:'Checklist', loadMore:'Load more', smartSync:'Excel Smart Sync', syncDesc:'Import new assignments without overwriting web progress.', chooseExcel:'Choose .xlsx files', uploadLimit:'Maximum 10 MB', import:'Preview files', export:'Export .xlsx', safeSync:'SAFE SYNC', syncTitle:'Your progress is protected.', syncNote:'Status, remarks and dates edited here remain protected on re-import.', batches:'Import history', batchDesc:'Delete only tasks first added by that batch.', file:'File', imported:'Imported', added:'Added', updated:'Updated', skipped:'Skipped', current:'Tasks', noBatches:'No imports yet.', changePin:'Change supervisor PIN', pinHelp:'Enter your current PIN and a new PIN (4–64 characters).', currentPin:'Current PIN', newPin:'New PIN', danger:'Danger zone', dangerDesc:'Remove all tasks and import history. A backup is made first.', clearAll:'Clear all tasks', unlockTitle:'Unlock supervisor', unlockHelp:'Enter the supervisor PIN to continue.', pin:'Supervisor PIN', cancel:'Cancel', unlock:'Unlock', phone:'Phone number', serial:'Serial number', location:'Location', model:'Model', lastLogon:'Last logged on', remark:'Remark', save:'Save', taskDetails:'Task details', typeDelete:'Type RESET to continue', delete:'Delete', edit:'Edit', call:'Call', whatsapp:'WhatsApp', navigate:'Navigate', copy:'Copy', copied:'Copied', showDetails:'Show details', hideDetails:'Hide details', saving:'Saving…', saved:'Saved', notSaved:'Not saved', retry:'Retry', noTasks:'No matching tasks. Try changing the filters or search.', chooseEngineer:'Select an engineer to see assignments.', allEngineers:'All engineers', allStatuses:'All statuses', noLocation:'No location set', noPhone:'No phone number', enterDate:'Choose a new date.', move:'Move task', newDate:'New date', manualAdded:'Manually added', confirmBatch:'Delete import batch?', confirmTask:'Delete this task?', confirmReset:'Clear all data?', backup:'A database backup is created before deletion. This cannot be undone.', resetWarning:'All tasks, checklists and import history will be removed.', confirmDetails:'File: {name}\nImported: {date}\nTasks affected: {count}', noFile:'No file selected.', importDone:'Batch #{id}: {added} added, {updated} updated, {skipped} skipped.', failed:'Could not reach the server. Please try again.', deleteDone:'Deletion complete.', pinDone:'PIN changed.', taskAdded:'Task added.', taskUpdated:'Task updated.', copyFailed:'Unable to copy. Long-press to copy.', morning:'Good morning', afternoon:'Good afternoon', evening:'Good evening', greeting:'{greeting}, {name}.', jobs:'{count} jobs today.', results:'{count} results', noName:'engineer', total:'Total', manualCount:'Manual', progress:'{done}/{total} completed', dateUnknown:'No date', area:'Area / location', saveRemark:'Save remark', backOnline:'Connection restored.', lastImport:'Last import: {name}', refresh:'Refresh', summary:'Summary', reschedule:'Reschedule', statusValues: {'Pending':'Pending','Appointment Set':'Appointment Set','In Progress':'In Progress','Completed':'Completed','Device Not Found':'Device Not Found','Reschedule':'Reschedule'}, checklistValues: {'Client Contacted':'Client Contacted','Appointment Confirmed':'Appointment Confirmed','Device Verified / Migrated':'Device Verified / Migrated','Completed':'Completed'}
  }
};
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const paths={
  filter:'M3 7h5m4 0h9M3 17h10m4 0h4M8 4h4v6H8zM13 14h4v6h-4z',
  shield:'M12 2 3 6v6q1 7 9 10 8-3 9-10V6z M8 12l3 3 5-6',
  user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21v-2a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v2',
  lock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3',
  eye:'M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  arrow:'M4 12h16m-7-7 7 7-7 7',
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  list:'M3 5h1m4 0h13M3 12h1m4 0h13M3 19h1m4 0h13',
  pin:'M20 10q0 5-8 12Q4 15 4 10a8 8 0 1 1 16 0M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  date:'M3 5h18v16H3zM7 3v4m10-4v4M3 10h18',
  call:'M5 3h4l2 5-3 2q2 4 6 6l2-3 5 2v4q0 3-4 2A19 19 0 0 1 3 7q-1-4 2-4Z',
  chat:'M4 17a10 10 0 1 1 4 4l-6 1z M8 8l2 2-1 1q1 3 4 4l1-1 2 2q-2 2-6-2t-2-6',
  navigate:'M2 11 22 2l-9 20-2-9z',
  down:'m6 9 6 6 6-6'
};
function icon(name){
  return `<svg class="glyph" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
}
$$('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
$$('.skyline').forEach(el=>el.innerHTML='<svg viewBox="0 0 520 338"><use href="#kl"/></svg>');
const logoImage=$('.login-logo img');
logoImage.onerror=()=>{logoImage.hidden=true;logoImage.nextElementSibling.hidden=false;};
if(logoImage.complete&&!logoImage.naturalWidth)logoImage.onerror();
function revealPassword(show){
  $('#loginPassword').type=show?'text':'password';
  $('#reveal').setAttribute('aria-label',show?'Hide password':'Show password');
  $('#reveal').innerHTML=icon('eye').replace('</svg>',show?'<path d="M3 3l18 18"/></svg>':'</svg>');
}
$('#reveal').onclick=()=>revealPassword($('#loginPassword').type==='password');
$('#staffLoginDialog').addEventListener('close',()=>revealPassword(false));

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const button = $('#themeToggle');
  const dark = theme === 'dark';
  button.setAttribute('aria-pressed', String(dark));
  button.setAttribute('aria-label', dark ? 'Switch to light mode' : 'Switch to dark mode');
  button.title = dark ? 'Switch to light mode' : 'Switch to dark mode';
  button.innerHTML = dark
    ? '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4m0-14.2-1.4 1.4M6.3 17.7l-1.4 1.4"/></svg><span class="theme-toggle-text">Light mode</span>'
    : '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.5 14.2A8.3 8.3 0 0 1 9.8 3.5 8.4 8.4 0 1 0 20.5 14.2Z"/></svg><span class="theme-toggle-text">Dark mode</span>';
}
let savedTheme;
try { savedTheme = localStorage.getItem('b2u-theme'); } catch (_) {}
setTheme(savedTheme === 'dark' || savedTheme === 'light' ? savedTheme : (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'));
$('#themeToggle').addEventListener('click', () => {
  const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  setTheme(theme);
  try { localStorage.setItem('b2u-theme', theme); } catch (_) {}
});
const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const state = { view:'engineer', section:'overview', meta:null, staffAuthenticated:false, unlocked:false, engineerTasks:[], supervisorTasks:[], batches:[], limit:20, editing:null, files:[], importing:false, selectedTask:null, request:0 };
function t(key, values = {}) { let text = dictionary.en[key] ?? key; for (const [k,v] of Object.entries(values)) text = text.replaceAll(`{${k}}`, String(v)); return text; }
function statusLabel(value) { return dictionary.en.statusValues[value] || value; }
function checklistLabel(value) { return dictionary.en.checklistValues[value] || value; }
function dateLabel(value) { if (!value) return t('dateUnknown'); return new Intl.DateTimeFormat('en-MY',{day:'numeric',month:'short',year:'numeric'}).format(new Date(`${value}T00:00:00`)); }
function dateTime(value) { if (!value) return '—'; return new Intl.DateTimeFormat('en-MY',{dateStyle:'medium',timeStyle:'short'}).format(new Date(value)); }
function utcDateTime(value) { if (!value) return '—'; return `${new Intl.DateTimeFormat('en-MY',{dateStyle:'medium',timeStyle:'short',timeZone:'Asia/Kuala_Lumpur'}).format(new Date(value))} MYT`; }
function digits(value) { return String(value || '').replace(/\D/g,''); }
function wa(value) { const number=digits(value); return number.startsWith('0') ? `60${number.slice(1)}` : number; }
function mask(value) { const s=String(value || ''); return s ? s.replace(/\d(?=(?:\D*\d){4})/g,'•') : t('noPhone'); }
function statusClass(value) { return value.toLowerCase().replaceAll(' ','-'); }
function chip(value) { const icons={'Pending':'◷','Appointment Set':'▣','In Progress':'◔','Completed':'✓','Device Not Found':'!','Reschedule':'↻'}; return `<span class="status-chip ${statusClass(value)}"><span aria-hidden="true">${icons[value]||'●'}</span> ${esc(statusLabel(value))}</span>`; }

async function api(url, options={}) {
  let response; try { response=await fetch(url,options); } catch { throw new Error(t('failed')); }
  if (!response.ok) { let data; try { data=await response.json(); } catch {} const detail=data?.detail; if(response.status===401 && detail==='Staff sign-in required' && !url.includes('/staff/login')) { resetStaffUI(); showStaffLogin(); } else if(response.status===401 && !url.includes('/unlock') && !url.includes('/staff/login')) { state.unlocked=false; updateSession(); } throw new Error(typeof detail==='string' ? detail : t('failed')); }
  return response.json();
}
function toast(message, error=false) { const item=document.createElement('div'); item.className=`toast ${error?'error-toast':''}`; if(error) item.setAttribute('role','alert'); const text=document.createElement('span'); text.textContent=message; item.append(text); if(error){ const close=document.createElement('button'); close.type='button'; close.textContent='×'; close.setAttribute('aria-label',t('cancel')); close.onclick=()=>item.remove(); item.append(close); } else setTimeout(()=>item.remove(),3500); const active=$$('dialog[open]').at(-1); if(active){let region=$('.toasts',active);if(!region){region=document.createElement('div');region.className='toasts';active.append(region);}region.append(item);}else $('#toasts').append(item); }
function translate() { $$('[data-i18n]').forEach(el=>el.textContent=t(el.dataset.i18n)); $$('[data-placeholder]').forEach(el=>el.placeholder=t(el.dataset.placeholder)); updateConnection(); updateSession(); fillFilters(); renderEngineer(); renderSummary(); renderSupervisor(); renderBatches(); }
function updateConnection(){ const online=navigator.onLine; $('#connection').textContent=t(online?'online':'offlineBadge'); $('#connection').classList.toggle('is-offline',!online); $('#offline').hidden=online; }
function updateSession(){ const label=$('#lockLabel'); const text=t(state.unlocked?'unlocked':'locked'); label.setAttribute('aria-label',text); label.title=text; label.innerHTML=state.unlocked?'<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 7-2.6M12 14v3"/></svg>':'<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 1 1 8 0v3M12 14v3"/></svg>'; if(!state.unlocked && state.view==='supervisor') switchView('engineer'); }
function selectOptions(el, options, first, label=x=>x) { const value=el.value; el.innerHTML=`<option value="">${esc(first)}</option>`+options.map(x=>`<option value="${esc(x)}">${esc(label(x))}</option>`).join(''); if(options.includes(value)) el.value=value; }
function fillFilters(){ if(!state.meta)return; const last=$('#engineerSelect').value || localStorage.getItem('b2u-engineer') || ''; selectOptions($('#engineerSelect'),state.meta.engineers,t('allEngineers')); if(state.meta.engineers.includes(last)) $('#engineerSelect').value=last; selectOptions($('#supervisorEngineer'),state.meta.engineers,t('allEngineers')); selectOptions($('#supervisorStatus'),state.meta.statuses,t('allStatuses'),statusLabel); selectOptions($('#taskFormStatus'),state.meta.statuses,t('allStatuses'),statusLabel); }
async function loadMeta(){ state.meta=await api('/api/meta'); try{sessionStorage.setItem('b2u-meta',JSON.stringify(state.meta));}catch{} fillFilters(); if(!$('#engineerDate').value) $('#engineerDate').value=localDate(); const last=state.meta.recent_import; $('#lastImport').textContent=last?t('lastImport',{name:last.filename}):t('noBatches'); }
function switchView(view){ if(!state.staffAuthenticated){showStaffLogin();return;} if(view==='supervisor'&&!state.unlocked){ openDialog($('#unlockDialog')); return; } state.view=view; for(const name of ['engineer','supervisor']) { $(`#${name}View`).hidden=name!==view; $(`#${name}Tab`).setAttribute('aria-selected',String(name===view)); } if(view==='supervisor'){loadSupervisor();if(state.section==='settings')loadStaffSettings();} else loadEngineer(); }
function switchSection(section){ state.section=section; for(const [name,id] of [['overview','overviewTab'],['sync','syncTab'],['settings','settingsTab']]) { $(`#${name}`).hidden=name!==section; $(`#${id}`).setAttribute('aria-selected',String(name===section)); } if(section==='settings' && state.unlocked)loadStaffSettings(); }
const dialogOpeners=new WeakMap(); function openDialog(dialog){ dialogOpeners.set(dialog,document.activeElement); dialog.showModal(); const target=$('input,button,select,textarea',dialog); if(target) target.focus(); }
$$('dialog').forEach(dialog=>{ dialog.addEventListener('close',()=>{ const opener=dialogOpeners.get(dialog); if(opener?.isConnected)opener.focus(); }); dialog.addEventListener('keydown',event=>{ if(event.key!=='Tab')return; const items=$$('button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),a[href]',dialog).filter(x=>x.offsetParent!==null); if(!items.length)return; if(event.shiftKey && document.activeElement===items[0]){event.preventDefault();items.at(-1).focus();} else if(!event.shiftKey && document.activeElement===items.at(-1)){event.preventDefault();items[0].focus();} }); });
let confirmResolve; function confirmAction(title, message, requireWord=false){ $('#confirmTitle').textContent=title; $('#confirmText').textContent=message; $('#confirmInputLabel').hidden=!requireWord; $('#confirmInput').value=''; $('#confirmButton').disabled=requireWord; openDialog($('#confirmDialog')); return new Promise(resolve=>{confirmResolve=resolve;}); }
$('#confirmInput').addEventListener('input',()=>$('#confirmButton').disabled=$('#confirmInput').value!=='RESET');
$('#confirmForm').addEventListener('submit',e=>{e.preventDefault(); if(!$('#confirmButton').disabled){const resolve=confirmResolve;confirmResolve=null;$('#confirmDialog').close();resolve?.(true);}});
$('#confirmDialog').addEventListener('close',()=>{if(confirmResolve){confirmResolve(false);confirmResolve=null;}});
document.addEventListener('click',event=>{const close=event.target.closest('[data-close-dialog]'); if(close)close.closest('dialog').close();});

function localDate(){ const now=new Date(); return `${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}-${String(now.getDate()).padStart(2,'0')}`; }
function greeting(){ const hour=new Date().getHours(); return t(hour<12?'morning':hour<18?'afternoon':'evening'); }
let engineerSequence=0;
function skeletons(){ $('#engineerTasks').innerHTML=Array.from({length:3},()=>'<div class="skeleton" aria-hidden="true"><i></i><i></i><i></i></div>').join(''); }
async function loadEngineer(){
  const engineer=$('#engineerSelect').value, day=$('#engineerDate').value, request=++engineerSequence;
  const cacheKey=`b2u-jobs:${engineer||'all'}:${day}`;
  if(!navigator.onLine){try{state.engineerTasks=JSON.parse(sessionStorage.getItem(cacheKey)||'[]');}catch{state.engineerTasks=[];}renderEngineer();return;}
  skeletons();
  try { const params=new URLSearchParams({appointment_date:day});if(engineer)params.set('engineer',engineer);const data=await api(`/api/tasks?${params}`); if(request!==engineerSequence)return; state.engineerTasks=data.tasks; try{sessionStorage.setItem(cacheKey,JSON.stringify(data.tasks));}catch{} renderEngineer(); }
  catch(error){ if(request!==engineerSequence)return; try{state.engineerTasks=JSON.parse(sessionStorage.getItem(cacheKey)||'[]');}catch{state.engineerTasks=[];} renderEngineer(); toast(error.message,true); }
}
function filteredEngineer(){ const query=$('#engineerSearch').value.trim().toLocaleLowerCase(); return state.engineerTasks.filter(task=>matchesOps(task,'engineer')).filter(task=>!query || ['hostname','client_name','serial_number','location'].some(key=>String(task[key]||'').toLocaleLowerCase().includes(query))); }
function renderEngineer(){
  showFilterSelection();
  if(!state.meta)return; const engineer=$('#engineerSelect').value; const all=state.engineerTasks; const tasks=filteredEngineer(); const done=all.filter(x=>x.status==='Completed').length;
  const selectedDate=$('#engineerDate').value;
  const jobs = !selectedDate ? `${all.length} ${all.length===1?'job':'jobs'} across all dates.` : selectedDate === localDate() ? `${all.length} ${all.length===1?'job':'jobs'} today.` : `${all.length} ${all.length===1?'job':'jobs'} on ${dateLabel(selectedDate)}.`;
  $('#greeting').textContent=`${t('greeting',{greeting:greeting(),name:engineer||'team'})}`; $('#jobText').textContent=jobs; $('#engineerCount').textContent=t('results',{count:tasks.length}); $('#dayProgressText').textContent=`${done} / ${all.length}`; $('#dayProgressBar').style.width=`${all.length?done/all.length*100:0}%`;
  $('#engineerClearSearch').hidden=!$('#engineerSearch').value.trim(); $('#engineerEmpty').hidden=!!tasks.length; $('#engineerEmpty').textContent=t('noTasks'); $('#engineerTasks').innerHTML=tasks.map(task=>taskCard(task,false)).join('');
}
function quickLinks(task){const phone=digits(task.contact_number), loc=task.location||''; return `<div class="quick-actions"><a class="quick-action" href="${phone?'tel:'+esc(phone):'#'}" ${phone?'':'aria-disabled="true"'}>${icon("call")} <span>${esc(t('call'))}</span></a><a class="quick-action whatsapp" href="${phone?'https://wa.me/'+esc(wa(task.contact_number)):'#'}" ${phone?'target="_blank" rel="noopener"':'aria-disabled="true"'}>${icon("chat")} <span>${esc(t('whatsapp'))}</span></a><a class="quick-action" href="${loc?'https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(loc):'#'}" ${loc?'target="_blank" rel="noopener"':'aria-disabled="true"'}>${icon("navigate")} <span>${esc(t('navigate'))}</span></a></div>`; }
function field(label,value,copy=false){return `<div class="info-field"><span>${esc(label)}</span><div><strong>${esc(value||'—')}</strong>${copy&&value?`<button type="button" class="copy" data-action="copy" data-value="${esc(value)}">${esc(t('copy'))}</button>`:''}</div></div>`;}
function statusOptions(task){return state.meta.statuses.map(x=>`<option value="${esc(x)}" ${x===task.status?'selected':''}>${esc(statusLabel(x))}</option>`).join('');}
function attachmentSection(){return `<section class="attachment-section" aria-label="Task files"><div class="checklist-header"><strong>Task files</strong></div><p class="attachment-help">PDF, images, Word or Excel. Up to 10 MB each, 25 MB total per upload.</p><input type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.doc,.docx,.xls,.xlsx" data-attachment-files aria-label="Choose task files"><p class="attachment-help" data-selected-files>No files selected.</p><div class="button-row"><button type="button" class="secondary compact" data-action="upload-attachments">Upload files</button><button type="button" class="secondary compact" data-action="clear-attachment-selection">Clear selection</button></div><p class="field-feedback" data-attachment-status role="status"></p><div data-attachment-list></div></section>`;}
function updateAttachmentCount(taskId,count){
 for(const tasks of [state.engineerTasks,state.supervisorTasks]){const task=tasks.find(item=>item.id===Number(taskId));if(task)task.attachment_count=count;}
 if(state.selectedTask?.id===Number(taskId))state.selectedTask.attachment_count=count;
 const current=[...state.engineerTasks,...state.supervisorTasks].find(item=>item.id===Number(taskId));if(current)refreshFlags(current);
 $$(`.task-card[data-id="${Number(taskId)}"] [data-attachment-count]`).forEach(el=>el.textContent=`${count} ${count===1?'file':'files'} uploaded`);
 try{sessionStorage.setItem(`b2u-jobs:${$('#engineerSelect').value||'all'}:${$('#engineerDate').value}`,JSON.stringify(state.engineerTasks));}catch{}
}
async function loadAttachments(card){
 const list=$('[data-attachment-list]',card);if(!list)return;list.textContent='Loading files…';
 try{const result=await api(`/api/tasks/${card.dataset.id}/attachments`);if(!card.isConnected)return;updateAttachmentCount(card.dataset.id,result.attachments.length);list.innerHTML=result.attachments.length?`<ul class="attachment-list">${result.attachments.map(file=>`<li><a href="/api/tasks/${encodeURIComponent(card.dataset.id)}/attachments/${encodeURIComponent(file.id)}" download>${esc(file.filename)}</a><small>${esc(dateTime(file.uploaded_at))} · ${(file.size_bytes/1024).toFixed(1)} KB</small><button type="button" class="danger-outline compact" data-action="delete-attachment" data-file-id="${file.id}" data-filename="${esc(file.filename)}" aria-label="Delete ${esc(file.filename)}">Delete</button></li>`).join('')}</ul>`:'<p class="attachment-help">No files uploaded yet.</p>';}
 catch(error){if(card.isConnected){list.textContent=`Could not load files: ${error.message}. Close and reopen details to retry.`;}}
}
function taskCard(task, supervisor){
 const done=task.checklist.filter(x=>x.checked).length; const items=task.checklist.map(item=>`<label class="check-item"><input type="checkbox" data-action="check" data-key="${esc(item.key)}" data-saved="${item.checked}" ${item.checked?'checked':''}><span>${esc(checklistLabel(item.label))}</span><span class="field-feedback" data-feedback="check-${esc(item.key)}" aria-live="polite"></span></label>`).join('');
 return `<article class="task-card" data-id="${task.id}"><div class="card-top">${chip(task.status)}${taskFlags(task)}<span class="appointment-badge" data-appointment-date aria-label="Appointment date: ${esc(dateLabel(task.appointment_date))}">${icon("date")} ${esc(dateLabel(task.appointment_date))}</span>${supervisor&&task.source==='manual'?`<span class="manual-badge">${esc(t('manualAdded'))} · ${esc(dateTime(task.created_at))}</span>`:''}</div><h3>${esc(task.client_name||'—')}</h3><p class="area">${icon("pin")} ${esc(task.location||t('noLocation'))}</p><div class="card-metrics"><span data-checklist-count>Checklist ${done}/${task.checklist.length}</span><span data-attachment-count>${Number.isInteger(task.attachment_count)?`${task.attachment_count} ${task.attachment_count===1?'file':'files'} uploaded`:'Files: —'}</span></div>${quickLinks(task)}<details class="task-details" ${supervisor?'open':''}><summary><span class="show-label">${esc(t('showDetails'))}</span><span class="hide-label">${esc(t('hideDetails'))}</span>${icon("down")}</summary><div class="details-content"><div class="info-grid">${field('Hostname',task.hostname,true)}${field(t('serial'),task.serial_number,true)}${field(t('phone'),task.contact_number,true)}${field('OS',task.os_name)}${field(t('model'),task.hw_model)}${field(t('lastLogon'),task.last_logged_on)}${field(t('date'),dateLabel(task.appointment_date))}${!supervisor&&!$('#engineerSelect').value?field(t('engineer'),task.engineer):''}${supervisor?field(t('source'),task.source==='excel'?`Excel · #${task.import_batch_id}`:task.source==='manual'?t('manual'):t('unknown')):''}</div><div class="update-grid"><label><span>${esc(t('status'))}</span><select data-action="status" data-saved="${esc(task.status)}">${statusOptions(task)}</select><span class="field-feedback" data-feedback="status" aria-live="polite"></span></label><label><span>${esc(t('remark'))}</span><textarea data-action="remark" data-saved="${esc(task.remark)}" rows="2">${esc(task.remark)}</textarea><span class="field-feedback" data-feedback="remark" aria-live="polite"></span><button type="button" class="secondary compact" data-action="save-remark">${esc(t('saveRemark'))}</button></label></div><div class="reschedule" data-reschedule ${task.status==='Reschedule'?'':'hidden'}><label><span>${esc(t('newDate'))}</span><input type="date" data-new-date value="${esc(task.appointment_date||'')}"></label><button type="button" class="primary" data-action="reschedule">${esc(t('move'))}</button></div><div class="checklist-header"><strong>${esc(t('checklist'))}</strong><span data-progress>${esc(t('progress',{done,total:task.checklist.length}))}</span></div><div class="checklist">${items}</div>${attachmentSection()}${supervisor?`<div class="button-row admin-actions"><button type="button" class="secondary" data-action="edit">${esc(t('edit'))}</button><button type="button" class="danger-outline" data-action="delete-task">${esc(t('delete'))}</button></div>`:''}</div></details></article>`;
}

const queues=new Map();
function updateCache(task){for(const list of [state.engineerTasks,state.supervisorTasks]){const index=list.findIndex(x=>x.id===task.id);if(index>=0)list[index]=task;} if(state.selectedTask?.id===task.id)state.selectedTask=task; try{sessionStorage.setItem(`b2u-jobs:${$('#engineerSelect').value||'all'}:${$('#engineerDate').value}`,JSON.stringify(state.engineerTasks));}catch{} }
function saveUpdate(card,body,feedbackKey,onSuccess,onFailure){
 const id=card.dataset.id, feedback=$(`[data-feedback="${feedbackKey}"]`,card); if(feedback)feedback.textContent=t('saving'); const previous=queues.get(id)||Promise.resolve();
 const run=previous.catch(()=>{}).then(async()=>{try{const result=await api(`/api/tasks/${id}`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});updateCache(result.task);refreshFlags(result.task); if(card.isConnected){if(body.appointment_date!==undefined){const badge=$('[data-appointment-date]',card);if(badge){const label=dateLabel(result.task.appointment_date);badge.innerHTML=`${icon("date")} ${esc(label)}`;badge.setAttribute('aria-label',`Appointment date: ${label}`);}const detail=$$('.info-field',card).find(item=>$('span',item)?.textContent===t('date'));const value=detail&&$('strong',detail);if(value)value.textContent=dateLabel(result.task.appointment_date);}if(body.status!==undefined){const el=$('.status-chip',card); if(el)el.outerHTML=chip(result.task.status);} if(feedback)feedback.textContent=t('saved'); const count=$('[data-progress]',card); if(count)count.textContent=t('progress',{done:result.task.checklist.filter(x=>x.checked).length,total:result.task.checklist.length});const metric=$('[data-checklist-count]',card);if(metric)metric.textContent=`Checklist ${result.task.checklist.filter(x=>x.checked).length}/${result.task.checklist.length}`; if(state.view==='engineer'){const all=state.engineerTasks,done=all.filter(x=>x.status==='Completed').length;$('#dayProgressText').textContent=`${done} / ${all.length}`;$('#dayProgressBar').style.width=`${all.length?done/all.length*100:0}%`;}} onSuccess?.(result.task); }
 catch(error){onFailure?.(); if(feedback&&card.isConnected){feedback.textContent=''; const message=document.createElement('span');message.textContent=`${t('notSaved')}: ${error.message} `; const retry=document.createElement('button');retry.type='button';retry.className='retry';retry.textContent=t('retry');retry.onclick=()=>saveUpdate(card,body,feedbackKey,onSuccess,onFailure); feedback.append(message,retry);} }});
 queues.set(id,run);run.finally(()=>{if(queues.get(id)===run)queues.delete(id);});return run;
}

async function loadSupervisor(){
 if(!state.unlocked)return;
 const params=new URLSearchParams();
 for(const [id,key] of [['supervisorEngineer','engineer'],['supervisorDate','appointment_date'],['supervisorSearch','search']]){
   const value=$('#'+id).value;
   if(value)params.set(key,value);
 }
 const request=++state.request;
 try{
   const [data,batches]=await Promise.all([api('/api/tasks?'+params),api('/api/imports')]);
   if(request!==state.request||!state.unlocked)return;
   const tasks=data.tasks.filter(task=>matchesOps(task,'supervisor'));
   const counts=Object.create(null);
   for(const task of tasks)counts[task.status]=(counts[task.status]||0)+1;
   state.summary={total:tasks.length,counts,manual_count:tasks.filter(task=>task.source==='manual').length};
   const status=$('#supervisorStatus').value,source=$('#supervisorSource').value;
   state.supervisorTasks=tasks.filter(task=>(!status||status===task.status)&&(!source||source===task.source));
   state.batches=batches.batches;state.limit=20;renderSupervisor();renderSummary();renderBatches();
 }catch(error){if(request===state.request)toast(error.message,true);}
}
function renderSummary(){if(!state.summary||!state.meta)return;const data=state.summary;$('#summaryCards').innerHTML=[{label:t('total'),count:data.total,status:''},...state.meta.statuses.map(status=>({label:statusLabel(status),count:data.counts[status]||0,status})),{label:t('manualCount'),count:data.manual_count,source:'manual'}].map(item=>{const active=item.source?$('#supervisorSource').value===item.source:!$('#supervisorSource').value&&$('#supervisorStatus').value===item.status;return `<button type="button" class="summary-tile ${active?'active':''}" data-summary-status="${esc(item.status??'')}" data-summary-source="${esc(item.source||'')}" aria-pressed="${active}"><span>${esc(item.label)}</span><strong>${item.count}</strong></button>`;}).join('');}
function renderSupervisor(){if(!state.meta)return; const tasks=state.supervisorTasks; $('#supervisorCount').textContent=t('results',{count:tasks.length});$('#supervisorEmpty').hidden=!!tasks.length;$('#supervisorEmpty').textContent=t('noTasks');$('#taskRows').innerHTML=tasks.slice(0,state.limit).map(task=>`<tr><td><strong>${esc(task.client_name||'—')}</strong>${task.source==='manual'?`<small>${esc(t('manualAdded'))} · ${esc(dateTime(task.created_at))}</small>`:''}</td><td>${esc(task.engineer)}</td><td>${esc(dateLabel(task.appointment_date))}</td><td>${chip(task.status)}${taskFlags(task)}</td><td>${task.checklist.filter(x=>x.checked).length}/${task.checklist.length}</td><td><button type="button" class="secondary compact" data-action="view-task" data-id="${task.id}">${esc(t('edit'))}</button></td></tr>`).join('');$('#loadMore').hidden=tasks.length<=state.limit;}
function renderBatches(){ $('#batchRows').innerHTML=state.batches.map(batch=>`<tr><td><strong>${esc(batch.filename)}</strong><small>#${batch.id}</small></td><td>${esc(dateTime(batch.imported_at))}</td><td>${batch.inserted_count}</td><td>${batch.updated_count}</td><td>${batch.skipped_count}</td><td>${batch.linked_task_count}</td><td><button type="button" class="danger-outline compact" data-action="delete-batch" data-id="${batch.id}">${esc(t('delete'))}</button></td></tr>`).join('');$('#batchEmpty').hidden=!!state.batches.length;}

function openTaskForm(task=null){state.editing=task?.id??null;const form=$('#taskForm');form.reset();fillFilters();$('#taskFormTitle').textContent=task?t('edit'):t('addTask');if(task){for(const [key,value] of Object.entries(task)){const field=form.elements.namedItem(key);if(field && typeof value!=='object')field.value=value??'';}}else{form.elements.appointment_date.value=localDate();form.elements.status.value='Pending';}openDialog($('#taskDialog'));}
document.addEventListener('click',async event=>{
 const view=event.target.closest('[data-view]'); if(view){switchView(view.dataset.view);return;}
 const section=event.target.closest('[data-section]');if(section){switchSection(section.dataset.section);return;}
 const tile=event.target.closest('[data-summary-status]');if(tile){$('#supervisorStatus').value=tile.dataset.summaryStatus;$('#supervisorSource').value=tile.dataset.summarySource;loadSupervisor();return;}
 const action=event.target.closest('[data-action]');if(!action)return; const card=action.closest('.task-card');const id=Number(action.dataset.id||card?.dataset.id);const task=state.supervisorTasks.find(x=>x.id===id)||state.engineerTasks.find(x=>x.id===id)||state.selectedTask;
 if(action.dataset.action==='copy'){try{await navigator.clipboard.writeText(action.dataset.value);action.textContent=t('copied');setTimeout(()=>action.textContent=t('copy'),2000);}catch{toast(t('copyFailed'),true);}return;}
 if(action.dataset.action==='view-task'){state.selectedTask=task;$('#detailContent').innerHTML=taskCard(task,true);openDialog($('#detailDialog'));loadAttachments($('.task-card',$('#detailContent')));return;}
 if(action.dataset.action==='clear-attachment-selection'){const input=$('[data-attachment-files]',card);if(input.disabled)return;input.value='';$('[data-selected-files]',card).textContent='No files selected.';$('[data-attachment-status]',card).textContent='Selection cleared.';$('[data-action="upload-attachments"]',card).textContent='Upload files';return;}
 if(action.dataset.action==='delete-attachment'){
   const fileId=Number(action.dataset.fileId),filename=action.dataset.filename;
   if(!fileId||!await confirmAction('Delete task file?',`Delete ${filename}? A database backup will be created first.`))return;
   action.disabled=true;try{await api(`/api/tasks/${id}/attachments/${fileId}`,{method:'DELETE'});$('[data-attachment-status]',card).textContent='File deleted. A backup was created.';await loadAttachments(card);}
   catch(error){$('[data-attachment-status]',card).textContent=`Could not delete file: ${error.message} Please try again.`;action.disabled=false;}return;
 }
 if(action.dataset.action==='upload-attachments'){
   const input=$('[data-attachment-files]',card),status=$('[data-attachment-status]',card),files=Array.from(input.files||[]);
   if(!files.length){status.textContent='Choose at least one file.';return;}
   if(files.length>10||files.some(file=>file.size>10*1024*1024)||files.reduce((sum,file)=>sum+file.size,0)>25*1024*1024){status.textContent='Choose at most 10 files, up to 10 MB each and 25 MB total.';return;}
   const form=new FormData();files.forEach(file=>form.append('files',file));action.disabled=true;input.disabled=true;status.textContent='Uploading…';
   try{const result=await api(`/api/tasks/${id}/attachments`,{method:'POST',body:form});input.value='';$('[data-selected-files]',card).textContent='No files selected.';action.textContent='Upload files';status.textContent=`${result.count} file(s) uploaded.`;await loadAttachments(card);}
   catch(error){status.textContent=`Upload failed or connection lost: ${error.message} Check uploaded files before retrying to avoid duplicates.`;action.textContent='Retry upload';await loadAttachments(card);}
   finally{action.disabled=false;input.disabled=false;}return;
 }
 if(action.dataset.action==='edit'){if($('#detailDialog').open)$('#detailDialog').close();openTaskForm(task);return;}
 if(action.dataset.action==='delete-task'){if(!await confirmAction(t('confirmTask'),`${task.client_name} · ${task.hostname||task.serial_number}\n\n${t('backup')}`))return;try{await api(`/api/admin/tasks/${id}`,{method:'DELETE'});if($('#detailDialog').open)$('#detailDialog').close();toast(t('deleteDone'));await loadMeta();await loadSupervisor();}catch(error){toast(error.message,true);}return;}
 if(action.dataset.action==='delete-batch'){const batch=state.batches.find(x=>x.id===id);if(!batch||!await confirmAction(t('confirmBatch'),`${t('confirmDetails',{name:batch.filename,date:dateTime(batch.imported_at),count:batch.linked_task_count})}\n\n${t('backup')}`))return;try{await api(`/api/imports/${id}`,{method:'DELETE'});toast(t('deleteDone'));await loadMeta();await loadSupervisor();}catch(error){toast(error.message,true);}return;}
 if(action.dataset.action==='restore-backup'){const filename=action.dataset.filename;if(!filename||!await confirmAction('Restore database backup?',`Restore ${filename}?\n\nThe current database will first be saved as a safety backup. All staff sessions will be revoked. Type RESET to confirm.`,true))return;action.disabled=true;try{const result=await api(`/api/admin/backups/${encodeURIComponent(filename)}/restore`,{method:'POST'});resetStaffUI();showStaffLogin(`${result.message} Safety backup: ${result.safety_backup}`);}catch(error){toast(error.message,true);action.disabled=false;}return;}
 if(action.dataset.action==='delete-audit'){const auditId=Number(action.dataset.id),entry=settingsLists.audit.items.find(item=>item.id===auditId);if(!entry||!await confirmAction('Delete audit event?',`Delete ${entry.action} from ${utcDateTime(entry.occurred_at)}? A database backup will be created first. This deletion is recorded in the audit log.`))return;action.disabled=true;try{await api(`/api/supervisor/audit-log/${auditId}`,{method:'DELETE'});toast('Audit event deleted.');await Promise.all([loadAuditLog(),loadBackups()]);}catch(error){toast(error.message,true);action.disabled=false;}return;}
 if(action.dataset.action==='delete-backup'){const filename=action.dataset.filename;if(!filename||!await confirmAction('Delete database backup?',`Delete ${filename}?\n\nThis backup cannot be restored after deletion. Keep another safe backup before continuing.`))return;action.disabled=true;try{await api(`/api/admin/backups/${encodeURIComponent(filename)}`,{method:'DELETE'});toast('Backup deleted.');await Promise.all([loadAuditLog(),loadBackups()]);}catch(error){toast(error.message,true);action.disabled=false;}return;}
 if(action.dataset.action==='save-remark'){const input=$('[data-action="remark"]',card);saveRemark(card,input);return;}
 if(action.dataset.action==='reschedule'){const date=$('[data-new-date]',card).value;if(!date){toast(t('enterDate'),true);return;}const control=$('[data-action="status"]',card);const version=Number(control.dataset.version||0)+1;control.dataset.version=version;saveUpdate(card,{status:'Reschedule',appointment_date:date},'status',()=>{control.dataset.saved='Reschedule';if(Number(control.dataset.version)===version){control.value='Reschedule';$('[data-reschedule]',card).hidden=false;}},()=>{if(Number(control.dataset.version)===version){control.value=control.dataset.saved;$('[data-reschedule]',card).hidden=control.value!=='Reschedule';}});}
});
document.addEventListener('click',event=>{if(event.target.closest('[aria-disabled="true"]'))event.preventDefault();});
document.addEventListener('toggle',event=>{if(event.target.matches('.task-details')&&event.target.open){const card=event.target.closest('.task-card');if(card)loadAttachments(card);}},true);
$('#engineerTasks').addEventListener('click',event=>{if(event.target.closest('a,button,input,select,textarea,summary,label'))return;const card=event.target.closest('.task-card');const details=card&&$('.task-details',card);if(details&&!event.target.closest('.details-content'))details.open=!details.open;});
document.addEventListener('change',event=>{const input=event.target,card=input.closest('.task-card');if(!card)return;
 if(input.matches('[data-attachment-files]')){const files=Array.from(input.files||[]);$('[data-selected-files]',card).textContent=files.length?`Selected: ${files.map(file=>file.name).join(', ')}`:'No files selected.';$('[data-attachment-status]',card).textContent='';$('[data-action="upload-attachments"]',card).textContent='Upload files';}
 if(input.dataset.action==='status'){const value=input.value,version=Number(input.dataset.version||0)+1;input.dataset.version=version;$('[data-reschedule]',card).hidden=value!=='Reschedule';if(value!=='Reschedule')saveUpdate(card,{status:value},'status',()=>{input.dataset.saved=value;if(Number(input.dataset.version)===version){input.value=value;$('[data-reschedule]',card).hidden=true;}},()=>{if(Number(input.dataset.version)===version){input.value=input.dataset.saved;$('[data-reschedule]',card).hidden=input.value!=='Reschedule';}});}
 if(input.dataset.action==='check'){const checked=input.checked,version=Number(input.dataset.version||0)+1;input.dataset.version=version;saveUpdate(card,{checklist:{[input.dataset.key]:checked}},`check-${input.dataset.key}`,()=>{input.dataset.saved=String(checked);if(Number(input.dataset.version)===version)input.checked=checked;},()=>{if(Number(input.dataset.version)===version)input.checked=input.dataset.saved==='true';});}
});
function saveRemark(card,input){const value=input.value;if(value===input.dataset.saved||value===input.dataset.pending)return;input.dataset.pending=value;saveUpdate(card,{remark:value},'remark',()=>{input.dataset.saved=value;if(input.dataset.pending===value)delete input.dataset.pending;},()=>{if(input.dataset.pending===value)delete input.dataset.pending;});}
document.addEventListener('focusout',event=>{if(event.target.matches('[data-action="remark"]'))saveRemark(event.target.closest('.task-card'),event.target);});

$$('[role="tablist"]').forEach(list=>list.addEventListener('keydown',event=>{if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;const tabs=$$('[role="tab"]',list),index=tabs.indexOf(document.activeElement);if(index<0)return;event.preventDefault();const next=event.key==='Home'?0:event.key==='End'?tabs.length-1:(index+(event.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length;tabs[next].focus();tabs[next].click();}));
$('#engineerSelect').onchange=()=>{localStorage.setItem('b2u-engineer',$('#engineerSelect').value);loadEngineer();};$('#engineerDate').onchange=loadEngineer;
for(const [id,offset] of [['prevDate',-1],['nextDate',1]])$(`#${id}`).onclick=()=>{const date=new Date(`${$('#engineerDate').value||localDate()}T12:00:00`);date.setDate(date.getDate()+offset);$('#engineerDate').value=`${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`;loadEngineer();};$('#today').onclick=()=>{$('#engineerDate').value=localDate();loadEngineer();};$('#allDates').onclick=()=>{$('#engineerDate').value='';loadEngineer();};
$('#engineerSearch').oninput=renderEngineer;$('#engineerClearSearch').onclick=()=>{$('#engineerSearch').value='';renderEngineer();$('#engineerSearch').focus();};
for(const id of ['supervisorEngineer','supervisorDate','supervisorStatus','supervisorSource'])$(`#${id}`).onchange=loadSupervisor;let searchTimer;$('#supervisorSearch').oninput=()=>{state.request++;clearTimeout(searchTimer);searchTimer=setTimeout(loadSupervisor,200);};$('#clearFilters').onclick=()=>{for(const id of ['supervisorEngineer','supervisorDate','supervisorStatus','supervisorSource','supervisorSearch','supervisorSite','supervisorAttention'])$(`#${id}`).value='';loadSupervisor();};$('#loadMore').onclick=()=>{state.limit+=20;renderSupervisor();};
$('#openTaskModal').onclick=()=>openTaskForm();
$('#taskForm').onsubmit=async event=>{event.preventDefault();const data=Object.fromEntries(new FormData(event.currentTarget));try{await api(state.editing===null?'/api/tasks':`/api/admin/tasks/${state.editing}`,{method:state.editing===null?'POST':'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});$('#taskDialog').close();toast(t(state.editing===null?'taskAdded':'taskUpdated'));await loadMeta();await loadSupervisor();}catch(error){toast(error.message,true);}};
$('#unlockForm').onsubmit=async event=>{event.preventDefault();$('#unlockError').textContent='';try{await api('/api/supervisor/unlock',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pin:$('#supervisorPin').value})});state.unlocked=true;updateSession();$('#unlockDialog').close();switchView('supervisor');}catch(error){$('#unlockError').textContent=error.message;}};
$('#lockSupervisor').onclick=async()=>{try{await api('/api/supervisor/lock',{method:'POST'});state.unlocked=false;updateSession();}catch(error){toast(error.message,true);}};
$('#changePinForm').onsubmit=async event=>{event.preventDefault();const form=event.currentTarget,button=$('button',form);button.disabled=true;$('#pinMessage').textContent=t('saving');try{await api('/api/supervisor/change-pin',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(form)))});form.reset();state.unlocked=false;updateSession();$('#pinMessage').textContent=`${t('pinDone')} Sign in to Supervisor again.`;}catch(error){$('#pinMessage').textContent=error.message;}finally{button.disabled=false;}};
$('#clearAllTasks').onclick=async()=>{if(!await confirmAction(t('confirmReset'),`${t('resetWarning')}\n\n${t('backup')}`,true))return;try{await api('/api/admin/tasks',{method:'DELETE'});toast(t('deleteDone'));await loadMeta();await loadSupervisor();}catch(error){toast(error.message,true);}};
const sites=['Bangi','Centre','Crystal Plaza','Branch'];
const myt=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Kuala_Lumpur',year:'numeric',month:'2-digit',day:'2-digit'});
function siteOf(task){
  return task.site || sites.find(site=>String(task.location||'').toLowerCase().includes(site.toLowerCase())) || 'Other';
}
function attention(task){
  if(task.status==='Completed')return task.attachment_count===0?'Missing report':'';
  return task.appointment_date && task.appointment_date<myt.format(new Date())?'Overdue':'';
}
function taskFlags(task){
  const alert=attention(task),site=siteOf(task);
  return `<span data-flags="${task.id}">${site==='Other'?'':esc(site)}${alert?'<strong class="attention">'+alert+'</strong>':''}</span>`;
}
function refreshFlags(task){
  $$('[data-flags="'+task.id+'"]').forEach(el=>el.outerHTML=taskFlags(task));
}
function matchesOps(task,view){
  const site=$('#'+view+'Site').value,flag=$('#'+view+'Attention').value;
  return (!site||site===siteOf(task))&&(!flag||flag===attention(task));
}
for(const view of ['engineer','supervisor']){
  const panel=$('.'+view+'-filters');
  for(const [key,label,items,first] of [
    ['Site','Site',[...sites,'Other'],'All sites'],
    ['Attention','Follow-up',['Overdue','Missing report'],'All tasks']
  ]){
    const wrapper=document.createElement('label'),select=document.createElement('select');
    wrapper.textContent=label;select.id=view+key;selectOptions(select,items,first);
    select.onchange=view==='engineer'?renderEngineer:loadSupervisor;
    wrapper.append(select);panel.insertBefore(wrapper,$('.search-field',panel));
  }
}

const mobileFilters=document.createElement('button');
mobileFilters.className='mobile-filters secondary';
mobileFilters.type='button';
mobileFilters.setAttribute('aria-controls','engineerFilters');
mobileFilters.setAttribute('aria-expanded','false');
$('#engineerFilters').before(mobileFilters);
mobileFilters.onclick=()=>{
  const open=$('#engineerFilters').classList.toggle('expanded');
  mobileFilters.setAttribute('aria-expanded',String(open));
};
function showFilterSelection(){
  const values=[$('#engineerSelect').value||t('allEngineers'),
    $('#engineerDate').value?dateLabel($('#engineerDate').value):'All dates',
    $('#engineerSite').value,$('#engineerAttention').value].filter(Boolean);
  mobileFilters.innerHTML=icon('filter')+'<span>Filters<small>'+esc(values.join(' · '))+'</small></span>'+icon('down');
}

async function previewImport(file,index,total){
  const dialog=$('#previewDialog'),confirm=$('#commitImport'),check=$('#recheck'),rows=$('#reviewRows');
  const edits=Object.create(null);
  let approved=null,expected='',corrections='',closed=false;
  $('#previewName').textContent=index+' of '+total+' · '+file.name;
  async function inspect(){
    const form=new FormData();
    corrections=JSON.stringify(edits);
    form.append('file',file);form.append('corrections',corrections);
    const data=await api('/api/import?preview=true',{method:'POST',body:form});
    if(closed)return;
    if(!state.unlocked)throw new Error('Unlock supervisor to continue.');
    expected=data.expected;
    const notes=[...data.excluded,...data.warnings];
    $('#previewResults').innerHTML=`
      <p><strong>${data.inserted} new · ${data.updated} updates · ${data.skipped} skipped</strong></p>
      <div class="table-wrap"><table><thead><tr><th>Sheet</th><th>Header row</th><th>Read</th><th>New</th><th>Update</th><th>Skip</th></tr></thead>
      <tbody>${data.breakdown.map(s=>`<tr><td>${esc(s.sheet)}</td><td>${s.header}</td><td>${s.added+s.updated+s.skipped}</td><td>${s.added}</td><td>${s.updated}</td><td>${s.skipped}</td></tr>`).join('')}</tbody></table></div>
      ${notes.length?'<ul>'+notes.map(note=>'<li>'+esc(note)+'</li>').join('')+'</ul>':''}
      <p>New tasks start as Pending. Edits apply only to this import.</p>
      ${data.review.length?'<strong>Review '+data.review.length+' rows. Open a row to correct it, then check edits.</strong>':''}`;
    rows.replaceChildren();
    for(const item of data.review){
      const detail=document.createElement('details');
      detail.innerHTML='<summary>'+esc(item.issues.join(' · '))+'</summary>';
      detail.ontoggle=()=>{
        if(!detail.open||detail.querySelector('input'))return;
        const grid=document.createElement('div');grid.className='form-grid';
        for(const [key,value] of Object.entries(item.fields)){
          const label=document.createElement('label'),input=document.createElement('input');
          label.textContent=key.replaceAll('_',' ');input.value=value;
          input.oninput=()=>{
            const sheet=edits[item.sheet]??=Object.create(null);
            (sheet[item.row]??={})[key]=input.value.trim();
            confirm.disabled=true;check.disabled=false;
          };
          label.append(input);grid.append(label);
        }
        detail.append(grid);
      };
      rows.append(detail);
    }
    confirm.disabled=data.inserted+data.updated===0;
    confirm.textContent=data.skipped?'Import and skip '+data.skipped:'Confirm import';
    check.hidden=!data.review.length;check.disabled=true;
  }
  await inspect();
  return new Promise(resolve=>{
    $('#skipFile').hidden=index===total;
    $('#skipFile').onclick=()=>{approved={skip:true};dialog.close();};
    confirm.onclick=()=>{approved={expected,corrections};dialog.close();};
    check.onclick=async()=>{
      check.disabled=true;check.textContent='Checking…';rows.inert=true;
      try{await inspect();}catch(error){if(!closed){toast(error.message,true);check.disabled=false;}}
      finally{if(!closed){rows.inert=false;check.textContent='Check edits';}}
    };
    dialog.addEventListener('close',()=>{
      closed=true;rows.inert=false;check.textContent='Check edits';
      rows.replaceChildren();$('#previewResults').replaceChildren();
      confirm.onclick=check.onclick=$('#skipFile').onclick=null;resolve(approved);
    },{once:true});
    openDialog(dialog);
  });
}

const cancelExcelSelection=document.createElement('button');
cancelExcelSelection.type='button';cancelExcelSelection.className='secondary';
cancelExcelSelection.textContent='Cancel selection';cancelExcelSelection.hidden=true;
$('#importButton').insertAdjacentElement('afterend',cancelExcelSelection);
cancelExcelSelection.onclick=()=>{
  if(state.importing)return;
  state.files=[];$('#excelFile').value='';$('#fileStatus').textContent='';
  $('#importButton').disabled=true;$('#importButton').textContent='Import file';cancelExcelSelection.hidden=true;
};
function chooseExcel(files){
  if(state.importing)return;
  const selected=Array.from(files||[]); if(!selected.length)return;
  if(selected.some(file=>!file.name.toLowerCase().endsWith('.xlsx')||file.size>10*1024*1024)){
    state.files=[];$('#excelFile').value='';$('#importButton').disabled=true;cancelExcelSelection.hidden=true;
    $('#fileStatus').textContent='Select .xlsx files no larger than 10 MB each.';return;
  }
  state.files=selected;
  $('#fileStatus').textContent=`${selected.length} file(s) selected: ${selected.map(file=>file.name).join(', ')}`;
  $('#importButton').disabled=false;$('#importButton').textContent='Preview files';cancelExcelSelection.hidden=false;
}
$('#excelFile').multiple=true;
$('#excelFile').onchange=event=>chooseExcel(event.target.files);
const dropZone=$('.drop-zone');for(const name of ['dragenter','dragover'])dropZone.addEventListener(name,event=>{event.preventDefault();dropZone.classList.add('dragging');});for(const name of ['dragleave','drop'])dropZone.addEventListener(name,event=>{event.preventDefault();dropZone.classList.remove('dragging');});dropZone.addEventListener('drop',event=>chooseExcel(event.dataTransfer.files));
$('#importButton').onclick=async()=>{
  if(!state.files.length||state.importing)return;
  state.importing=true;const button=$('#importButton'),input=$('#excelFile'),files=state.files.slice(),failed=[],results=[];
  button.disabled=true;input.disabled=true;cancelExcelSelection.disabled=true;
  try{
    for(const [index,file] of files.entries()){
      $('#fileStatus').textContent=`Checking ${index+1} of ${files.length}: ${file.name}…`;
      const form=new FormData();form.append('file',file);
      try{
        const reviewed=await previewImport(file,index+1,files.length);
        if(!reviewed){results.push('Cancelled remaining files.');break;}
        if(reviewed.skip){results.push(file.name+': skipped by supervisor.');continue;}
        form.append('corrections',reviewed.corrections);
        form.append('expected',reviewed.expected);
        $('#fileStatus').textContent='Importing '+file.name+'…';
        const result=await api('/api/import',{method:'POST',body:form});results.push(`${file.name}: ${t('importDone',{id:result.batch_id,added:result.inserted,updated:result.updated,skipped:result.skipped})}${result.sheets?.length?' Sheets: '+result.sheets.join(', ')+'.':''}${result.errors.length?' '+result.errors.join(' '):''}${result.warnings?.length?' '+result.warnings.join(' '):''}`);}
      catch(error){failed.push(file);results.push(`${file.name}: Failed — ${error.message}`);}
    }
    state.files=failed;input.value='';
    $('#fileStatus').textContent=results.join('\n')+(failed.length?'\nRetry will only import failed files.':'');
    try{await loadMeta();await loadSupervisor();}catch(error){toast(`Imports finished, but refreshing failed: ${error.message}`,true);}
  }finally{state.importing=false;input.disabled=false;button.disabled=!state.files.length;button.textContent=state.files.length?'Retry failed files':'Preview files';cancelExcelSelection.disabled=false;cancelExcelSelection.hidden=!state.files.length;}
};
function setTaskLayout(layout){
  const list=layout==='list';$('#engineerTasks').classList.toggle('list-mode',list);
  $('#cardsView').setAttribute('aria-pressed',String(!list));$('#listView').setAttribute('aria-pressed',String(list));
  try{localStorage.setItem('b2u-task-layout',list?'list':'cards');}catch{}
}
$('#cardsView').onclick=()=>setTaskLayout('cards');$('#listView').onclick=()=>setTaskLayout('list');
try{setTaskLayout(localStorage.getItem('b2u-task-layout'));}catch{setTaskLayout('cards');}
window.addEventListener('offline',()=>{updateConnection();});window.addEventListener('online',()=>{updateConnection();toast(t('backOnline'));if(state.view==='engineer')loadEngineer();else loadSupervisor();});
function resetStaffUI(){
  state.files=[];$('#excelFile').value='';$('#importButton').disabled=true;$('#fileStatus').textContent='';cancelExcelSelection.hidden=true;
  state.staffAuthenticated=false;state.unlocked=false;state.meta=null;state.engineerTasks=[];state.supervisorTasks=[];state.selectedTask=null;state.summary=null;state.batches=[];state.view='engineer';engineerSequence++;state.request++;
  $('#portalMain').hidden=true;$('#portalNav').hidden=true;$('#staffLogout').hidden=true;$('#engineerView').hidden=false;$('#supervisorView').hidden=true;$('#engineerTab').setAttribute('aria-selected','true');$('#supervisorTab').setAttribute('aria-selected','false');$('#engineerTasks').innerHTML='';$('#taskRows').innerHTML='';$('#detailContent').innerHTML='';$('#summaryCards').innerHTML='';$('#batchRows').innerHTML='';$('#currentStaffId').textContent='—';
  try{for(let i=sessionStorage.length-1;i>=0;i--){const key=sessionStorage.key(i);if(key?.startsWith('b2u-'))sessionStorage.removeItem(key);}}catch{}
}
function showStaffLogin(message=''){for(const dialog of $$('dialog[open]'))if(dialog.id!=='staffLoginDialog')dialog.close();$('#staffLoginError').textContent=message;if(!$('#staffLoginDialog').open)openDialog($('#staffLoginDialog'));}
$('#staffLoginDialog').addEventListener('cancel',event=>event.preventDefault());
async function setupStaff(){state.staffAuthenticated=true;const session=await api('/api/supervisor/session');state.unlocked=session.unlocked;updateSession();await loadMeta();$('#portalNav').hidden=false;$('#portalMain').hidden=false;$('#staffLogout').hidden=false;await loadEngineer();}
$('#staffLoginForm').onsubmit=async event=>{event.preventDefault();const form=event.currentTarget,button=$('button[type="submit"]',form);button.disabled=true;$('#staffLoginError').textContent='';try{await api('/api/staff/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(form)))});await setupStaff();form.reset();$('#staffLoginDialog').close();}catch(error){$('#staffLoginError').textContent=error.message;}finally{button.disabled=false;}};
$('#staffLogout').onclick=async()=>{try{await api('/api/staff/logout',{method:'POST'});resetStaffUI();showStaffLogin();}catch(error){toast(error.message,true);}};
const settingsLists={audit:{items:[],expanded:false},backups:{items:[],expanded:false}};
function sizeMB(bytes){return (bytes/1048576).toFixed(1)+' MB';}
function showStorage(storage){
  const used=100*(1-storage.free/storage.total);
  $('#diskUsage').innerHTML=`<strong>Storage · ${used.toFixed(1)}% used</strong>
    <progress aria-label="Disk used" value="${used}" max="100"></progress>
    <p>Database incl. files: ${sizeMB(storage.database)} · Backups: ${sizeMB(storage.backups)}</p>
    <p>Disk free: ${sizeMB(storage.free)} of ${sizeMB(storage.total)} (filesystem, not plan quota)</p>
    ${used>=80||storage.free<2*storage.database?'<strong class="attention">Low storage. Review backups before importing or uploading files.</strong>':''}`;
}
$('#cleanup').onclick=async()=>{
  const days=Number($('#keepDays').value),cutoff=Date.now()-days*86400000;
  const old=settingsLists.backups.items.filter(b=>b.valid).slice(1).filter(b=>Date.parse(b.created_at)<cutoff);
  if(!old.length){toast('No eligible backups for this period.');return;}
  const filenames=old.map(b=>b.filename);
  const size=sizeMB(old.reduce((sum,b)=>sum+b.size_bytes,0));
  if(!await confirmAction('Delete '+old.length+' backups?',size+' older than '+days+' days. This cannot be undone.\n\n'+filenames.join('\n'),true))return;
  try{
    const result=await api('/api/admin/backups/cleanup?days='+days,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(filenames)});
    toast(result.deleted+' backups deleted.');
  }catch(error){toast(error.message,true);}
  await loadStaffSettings();
};
function makeSeeMore(emptySelector,rowsId,onToggle){
  const button=document.createElement('button');button.type='button';button.className='secondary compact';button.hidden=true;
  button.setAttribute('aria-controls',rowsId);button.setAttribute('aria-expanded','false');
  $(emptySelector).insertAdjacentElement('afterend',button);button.addEventListener('click',onToggle);return button;
}
const auditMore=makeSeeMore('#auditEmpty','auditRows',()=>{settingsLists.audit.expanded=!settingsLists.audit.expanded;renderAudit(settingsLists.audit.items);});
const backupsMore=makeSeeMore('#backupEmpty','backupRows',()=>{settingsLists.backups.expanded=!settingsLists.backups.expanded;renderBackups(settingsLists.backups.items);});
$('#auditRows').closest('table').querySelector('th').textContent='Time (MYT)';
$('#auditRows').closest('table').querySelector('thead tr').insertAdjacentHTML('beforeend','<th>Actions</th>');
function updateSeeMore(button,expanded,count){button.hidden=count<=5;button.textContent=expanded?'See less':`See more (${count-5} more)`;button.setAttribute('aria-expanded',String(expanded));}
function renderAudit(events){settingsLists.audit.items=events;const visible=settingsLists.audit.expanded?events:events.slice(0,5);$('#auditRows').innerHTML=visible.map(event=>{const details=Object.entries(event.details||{}).map(([key,value])=>`${key}: ${typeof value==='object'?JSON.stringify(value):value}`).join(' · ');return `<tr><td>${esc(utcDateTime(event.occurred_at))}</td><td>${esc(event.actor)}</td><td>${esc(event.action)}</td><td>${esc(event.entity_type)}${event.entity_id?` #${esc(event.entity_id)}`:''}</td><td>${esc(details||'—')}</td><td><button type="button" class="danger-outline compact" data-action="delete-audit" data-id="${event.id}">Delete</button></td></tr>`;}).join('');$('#auditEmpty').hidden=events.length>0;updateSeeMore(auditMore,settingsLists.audit.expanded,events.length);}
async function loadAuditLog(){const data=await api('/api/supervisor/audit-log?limit=100');renderAudit(data.events);}
function renderBackups(backups){settingsLists.backups.items=backups;const visible=settingsLists.backups.expanded?backups:backups.slice(0,5);$('#backupRows').innerHTML=visible.map(backup=>`<tr><td>${esc(backup.filename)}</td><td>${esc(utcDateTime(backup.created_at))}</td><td>${(backup.size_bytes/1024).toFixed(1)} KB</td><td>${backup.valid?'Verified':'Invalid'}</td><td><div class="button-row">${backup.valid?`<button type="button" class="secondary compact" data-action="restore-backup" data-filename="${esc(backup.filename)}">Restore</button>`:''}<button type="button" class="danger-outline compact" data-action="delete-backup" data-filename="${esc(backup.filename)}">Delete</button></div></td></tr>`).join('');$('#backupEmpty').hidden=backups.length>0;updateSeeMore(backupsMore,settingsLists.backups.expanded,backups.length);}
async function loadBackups(){const data=await api('/api/admin/backups');renderBackups(data.backups);showStorage(data.storage);}
async function loadStaffSettings(){try{const [credentials]=await Promise.all([api('/api/supervisor/staff-credentials'),loadAuditLog(),loadBackups()]);$('#currentStaffId').textContent=credentials.staff_id;}catch(error){toast(error.message,true);}}
$('#refreshAudit').onclick=()=>loadAuditLog().catch(error=>toast(error.message,true));
$('#refreshBackups').onclick=()=>loadBackups().catch(error=>toast(error.message,true));
$('#staffCredentialsForm').onsubmit=async event=>{event.preventDefault();const form=event.currentTarget,button=$('button[type="submit"]',form),values=Object.fromEntries(new FormData(form));if(values.password!==values.confirm_password){$('#staffCredentialsMessage').textContent='Passwords do not match. Please try again.';return;}if(!await confirmAction('Update staff credentials?','All staff, including you, will be signed out and need the new ID and password.'))return;button.disabled=true;$('#staffCredentialsMessage').textContent='Saving…';try{const result=await api('/api/supervisor/staff-credentials',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({staff_id:values.staff_id,password:values.password})});form.reset();resetStaffUI();showStaffLogin(result.message);}catch(error){$('#staffCredentialsMessage').textContent=error.message;}finally{button.disabled=false;}};
async function init(){updateConnection();translate();$('#logo').onload=()=>$('#logoFallback').hidden=true;$('#logo').onerror=()=>{$('#logo').hidden=true;};$('#logo').src='/static/beyond2u-logo.png';try{await api('/api/staff/session');await setupStaff();}catch(error){resetStaffUI();showStaffLogin(navigator.onLine?'':'Connect to the server to sign in.');}}init();
