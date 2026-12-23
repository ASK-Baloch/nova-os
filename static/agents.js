'use strict';
items.splice(1,0,['workforce','◈','Agent center']);
pages.workforce='Agent center';
suitePages.workforce=workforce;
suitePages.assistant=assistant;
const agentLevels=['Off','Observe','Recommend','Routine reminders','Coordinate dependencies'];
const workforceData=()=>state.d.workforce||{agents:[],runs:[],jobs:[],notes:[],provider:'Local rules'};
const agentButton=(label,op,id='',primary=false)=>`<button type="button" class="${primary?'primary':'secondary'}" data-agent-op="${op}" data-key="${e(id)}">${e(label)}</button>`;
const agentOptions=()=>workforceData().agents.filter(a=>a.level).map(a=>[a.name,a.name+' · '+a.focus]);
const ownAgent=()=>admin()?'NOVA':workforceData().personal;
const agentTime=s=>new Date(s).toLocaleString('en-GB',{timeZone:state.d.timezone,dateStyle:'medium',timeStyle:'short'});
function dayPlan(){
  const mine=state.d.tasks.filter(t=>t.assignee===state.user.id&&t.status!=='done');
  const waiting=mine.filter(t=>t.status==='blocked'||t.needs.some(p=>!p.done));
  const count=mine.filter(t=>t.due_date<=state.d.date).length;
  return card(`${workforceData().personal||'NOVA'} · My day`,
    `<p class="muted">${count} due or overdue · ${waiting.length} blocked or waiting</p>`+taskRows(mine.slice(0,5)),
    agentButton('Get support','support'));
}
function jobView(j){
  let buttons='';
  const outgoing=admin()||state.user.dept===j.origin;
  const incoming=admin()||state.user.dept===j.destination;
  if(lead()&&j.state==='proposed'&&outgoing)
    buttons=agentButton('Review & send','send',j.id)+agentButton('Reject','reject',j.id);
  if(lead()&&j.state==='sent'&&incoming)buttons=agentButton('Accept','accept',j.id);
  if(lead()&&j.state==='accepted'&&incoming)buttons=agentButton('Resolve','resolve',j.id);
  const references=[j.task,j.prerequisite].filter(x=>x&&state.d.tasks.some(t=>t.id===x));
  buttons+=references.map(id=>`<button class="ghost" data-task="${id}">Task #${id}</button>`).join('');
  return row(`#${j.id} · ${j.origin} → ${j.destination}`,j.state+' · '+agentTime(j.updated),buttons,j.message);
}
function workforce(){
  const w=workforceData(),on=w.agents.filter(a=>a.level).length;
  const latest=w.runs[0],open=w.jobs.filter(j=>['proposed','sent','accepted'].includes(j.state));
  const status=w.paused?'Paused':w.automatic?'Scheduled':'Manual only';
  const controls=agentButton('Refresh','refresh')+(admin()?agentButton(w.paused?'Resume':'Pause all',w.paused?'resume':'pause')+
    (!w.paused?agentButton('Run now','run','',true):''):'');
  const hero=`<section class="agent-hero"><div><span class="eyebrow">Rules · ${e(status)} · ${e(state.d.timezone)}</span>
    <h2>${on} enabled · ${open.length} open requests</h2>
    <p>${e(w.provider)}${admin()?` · ${w.used||0} / ${w.limit||0} model calls today`:''}</p></div>
    <div class="actions">${admin()?agentButton('Daily limit','limit'):''}${jump('Ask an agent','assistant')}</div></section>`;
  const registry=w.agents.map(a=>{
    const last=w.runs.find(r=>r.agent===a.name);
    return `<article class="card"><div class="card-head"><h3>${e(a.name)}</h3>${admin()?agentButton('Configure','configure',a.name):''}</div>
      <span class="pill ${a.level?'done':'blocked'}">${e(agentLevels[a.level])}</span>
      <p class="copy">${e(a.focus)}</p><small>${e(a.times.split(',').join(' · '))}</small>
      ${last?`<p class="muted">Last report · ${e(agentTime(last.created))}</p>`:''}</article>`;
  }).join('');
  const history=w.runs.length?card('Briefing history',`<label>Saved briefings<select id="agent-history">${w.runs.map(r=>
    `<option value="${r.id}">${e(r.agent)} · ${e(r.slot.startsWith('Manual')?'Manual '+agentTime(r.created):r.slot)}</option>`).join('')}</select></label>
    <p id="agent-summary" class="copy">${e(latest.summary)}</p>`):card('Briefing history',empty('No reports yet','Scheduled reports appear here for authorized leads.'));
  return header('Agent center','Department support and executive reporting',controls)+hero+
    `<div class="sections"><div class="stack">${lead()?history:''}${dayPlan()}</div><div class="stack">${card('Support requests',list(w.jobs.map(jobView)),agentButton('New','support'))}</div></div>`+
    `<h2 class="agent-heading">Agent directory</h2><div class="projects-grid">${registry}</div>`;
}
function conversations(){
  const notes=workforceData().notes;
  return notes.length?notes.map(note=>`<details class="agent-note"><summary>${e(note.agent)} · ${e(note.kind)} · ${e(agentTime(note.created))}</summary>
      <p class="copy">${e(note.body)}</p>${agentButton('Delete','forget',note.id)}</details>`).join(''):
      empty('No saved history','Your questions and saved preferences appear here.');
}
function assistant(){
  const w=workforceData(),available=agentOptions();
  const model=w.provider!=='Local rules';
  const message=model?`Using ${w.provider} sends your question, recent exchanges, saved preferences and scoped work records to the configured model.`:
    'Local rules · Ask for blocked work, overdue tasks, decisions, a daily update or article keywords.';
  const form=w.paused||!available.length?empty('Agents unavailable','Check the agent center.'):
    '<form id="ask">'+select('Agent','agent',available,ownAgent())+
    select('Scope','personal',[['false','Authorized workspace'],['true','My work']])+
    (model?select('Analysis','rules',[['true','Local rules'],['false',w.provider+' · use one call']]):'')+
    area('Question','question','',true)+
    `<div class="actions">${['What needs attention?','Blocked tasks','Draft daily update','Suggest subtasks'].map(q=>agentButton(q,'prompt',q)).join('')}</div>`+
    '<button class="primary">Ask agent</button></form><div class="copy notice" id="answer" aria-live="polite"></div>';
  return header('NOVA AI',message,jump('Agent center','workforce'))+
    '<div class="sections"><div class="stack">'+card('Ask your assistant',form)+dayPlan()+'</div>'+
    card('Private history',`<div id="agent-notes">${conversations()}</div>`,agentButton('Remember','remember'))+'</div>';
}
document.addEventListener('change',ev=>{
  if(ev.target.id==='agent-history'){
    const report=workforceData().runs.find(r=>r.id===Number(ev.target.value));
    if(report)document.getElementById('agent-summary').textContent=report.summary;
  }
});
document.addEventListener('click',async ev=>{
  const button=ev.target.closest('[data-agent-op]');
  if(!button)return;
  const {agentOp:op,key}=button.dataset,w=workforceData();
  const save=async (fields={})=>{
    const result=await api('agents','POST',{action:op,...fields});
    await after(op==='run'?`${result.count} briefings saved.`:'Agent center updated.');
  };
  try{
    if(op==='prompt'){
      const form=document.getElementById('ask');
      form.elements.question.value=key;
      form.elements.question.focus();
      return;
    }
    if(op==='refresh')return await after('Up to date.');
    if(op==='configure'){
      const a=w.agents.find(a=>a.name===key);
      return modalForm('Configure '+key,select('Autonomy','level',agentLevels.map((v,i)=>[i,i+' · '+v]),a.level)+
        input('Weekday schedule · HH:MM separated by commas','times','text',a.times)+
        area('Specialty for advisory model responses','text',a.focus,true)+
        '<p class="form-hint">Level 4 automatically sends cross-team dependency requests. Permissions and monitoring rules stay fixed.</p>',
        'Save',fields=>save({...fields,agent:key}));
    }
    if(op==='support')return modalForm('Request support',select('Destination','destination',DEPTS.map(d=>[d,d]),state.user.dept)+
      area('Message visible to reviewing leads and the receiving department head','text','',true)+
      '<p class="form-hint">Your lead or an admin reviews the message before sending. Keep sensitive data out.</p>','Submit for review',save);
    if(op==='remember')return modalForm('Save private preference',select('Agent','agent',agentOptions(),ownAgent())+
      area('Preference or context · up to 500 characters','text','',true),'Remember',save);
    if(op==='limit')return modalForm('Company model budget',input('Maximum calls per day · 0 disables model use','id','number',w.limit,true,'min="0" max="1000"'),'Save',save);
    if(op==='send'){
      const job=w.jobs.find(j=>j.id===Number(key));
      return modalForm('Send to '+job.destination,`<p class="copy">${e(job.message)}</p>`,'Send',()=>save({id:Number(key)}));
    }
    if(op==='forget')return modalForm('Delete saved entry?','<p>This removes the entry from private history.</p>','Delete',()=>save({id:Number(key)}));
    button.disabled=true;
    await save(key?{id:Number(key)}:{});
  }catch(err){notify(err.message,true)}finally{button.disabled=false}
});
(async()=>{try{state.user=await api('me');await initialize()}catch(err){loginView()}})();
// Refresh idle read-only views without replacing an active form or selected report.
if(typeof window!=='undefined')window.setInterval(async()=>{
  const before=state.d,page=state.page;
  if(!state.user||!before||document.hidden||modal.open||!document.getElementById('page')||
     !['overview','inbox','workforce'].includes(page))return;
  const history=document.getElementById('agent-history');
  if(history&&history.selectedIndex>0)return;
  try{
    const fresh=await api('dashboard');
    if(state.d!==before||state.page!==page||!state.user||state.user.id!==fresh.user.id||modal.open||
       document.activeElement?.matches("input,textarea,select")||!document.getElementById('page'))return;
    if(JSON.stringify(fresh)!==JSON.stringify(before)){
      state.d=fresh;
      state.user=fresh.user;
      render();
    }
  }catch{/* Keep the visible view intact during a temporary connection failure. */}
},60000);
