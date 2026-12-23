'use strict';
const modules = [
  ['board','▥','Kanban'],['calendar','□','Calendar'],['inbox','◫','Notifications'],
  ['decisions','✓','Approvals'],['planning','▧','Workload'],['library','▤','Knowledge'],
  ['sales','◎','CRM & quotes'],['finance','◈','Finance'],['assistant','✧','NOVA AI'],['rules','↻','Automations']
];
items.splice(3,0,...modules);
for(const [id,,title] of modules) pages[id]=title;
const allowedPage=id=>id==='finance'?admin():!['sales','rules','planning'].includes(id)||lead();
const records=(...kinds)=>state.d.records.filter(r=>kinds.includes(r.kind));
const money=cents=>new Intl.NumberFormat('en-PK',{style:'currency',currency:'PKR'}).format(cents/100);
const btn=(label,op,id=0,val=0)=>`<button class="secondary" data-op="${op}" data-id="${id}" data-val="${val}">${e(label)}</button>`;
const jump=(title,page)=>`<button class="ghost" data-page="${page}">${e(title)} →</button>`;
const list=rows=>rows.length?`<div class="report-list">${rows.join('')}</div>`:empty('Nothing here yet','New entries will appear here.');
const row=(title,sub,buttons='',body='')=>`<article><h3>${e(title)}</h3><small>${e(sub)}</small>${body?`<p class="copy">${e(body)}</p>`:''}<div class="actions">${buttons}</div></article>`;
const pending=()=>records('request','quote').filter(r=>r.stage==='pending');
const unread=()=>state.d.notices.filter(x=>!x.read).length;
function pulse(){
  const waiting=state.d.tasks.filter(t=>t.needs.some(p=>!p.done)).length;
  return `<section class="pulse">${jump(`${unread()} unread`,'inbox')}${jump(`${pending().length} pending decisions`,'decisions')}${jump(`${waiting} waiting on tasks`,'board')}${jump('Ask NOVA','assistant')}</section>`;
}
function board(){
  return header('Kanban','Drag a card to change status or select its title to update it.',lead()?action('New task','new-task'):'')+
  '<div class="lanes">'+Object.entries(STATUS).map(([key,name])=>{
    const group=state.d.tasks.filter(t=>t.status===key);
    return `<section data-lane="${key}">${badge(key)} · ${group.length}`+group.map(t=>
      `<article draggable="true" data-drag="${t.id}" class="card"><button class="ghost" data-task="${t.id}">${e(t.title)}</button>
      <small>${e(t.project_name)} · ${e(t.assignee_name)}</small><p class="${overdue(t)?'danger-text':'muted'}">${niceDate(t.due_date)} · ${e(t.priority)}</p>
      ${e(t.blocker)}${t.needs.map(p=>`<p>${p.done?'✓':'Waiting for'} ${e(p.title)} ${lead()&&p.id?btn('Remove','unlink',t.id,p.id):''}</p>`).join('')}
      ${lead()&&key!=='done'?btn('Add prerequisite','link',t.id):''}</article>`).join('')+'</section>';
  }).join('')+'</div>';
}
document.addEventListener('dragstart',ev=>{
  const card=ev.target.closest('[data-drag]');
  if(card)ev.dataTransfer.setData('application/x-nova',card.dataset.drag);
});
document.addEventListener('dragover',ev=>{if(ev.target.closest('[data-lane]'))ev.preventDefault()});
document.addEventListener('drop',async ev=>{
  const status=ev.target.closest('[data-lane]')?.dataset.lane;
  if(!status)return;
  ev.preventDefault();
  const t=state.d.tasks.find(t=>t.id===Number(ev.dataTransfer.getData('application/x-nova')));
  if(!t||t.status===status)return;
  if(status==='blocked')return editTask(t.id,status);
  try{await api('tasks/'+t.id,'PATCH',{status});await after('Moved to '+STATUS[status])}
  catch(err){notify(err.message,true)}
});
let monthOffset=0;
function calendar(){
  const start=new Date(state.d.date+'T00:00:00Z');
  start.setUTCDate(1);
  start.setUTCMonth(start.getUTCMonth()+monthOffset);
  const month=start.toISOString().slice(0,7);
  let cells='<div class="month">'+['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(d=>`<small>${d}</small>`).join('')+'<div></div>'.repeat((start.getUTCDay()+6)%7);
  while(start.toISOString().startsWith(month)){
    const day=start.toISOString().slice(0,10);
    cells+=`<div class="${day===state.d.date?'current':''}">${start.getUTCDate()}`+
      state.d.tasks.filter(t=>t.due_date===day).map(t=>`<button class="ghost" data-task="${t.id}">${e(t.title)}</button>`).join('')+
      records('event','contact','quote').filter(r=>r.day===day).map(r=>`<p>${e(r.kind)} · ${e(r.title)} ${e(r.kind==='event'?r.body:'')}</p>`).join('')+'</div>';
    start.setUTCDate(start.getUTCDate()+1);
  }
  return header('Calendar','Deadlines, department events, follow-ups and quote expiries.',lead()?btn('New event','event'):'')+
    card(month,'<div class="table-wrap">'+cells+'</div></div>',btn('Previous','prev')+btn('Today','now')+btn('Next','next'));
}
function inbox(){
  return header('Notifications','Current alerts and assignments. Refresh to check for changes.',btn('Refresh','reload'))+
    card(`${unread()} unread`,list([...state.d.notices].sort((a,b)=>a.read-b.read).map(x=>row(x.label,x.read?'Read':'Unread',
      jump('Open',x.page)+(x.read?'':btn('Mark read','read',state.d.notices.indexOf(x)))))));
}
function planning(){
  return header('Workload','Capacity is the maximum number of concurrent open tasks per person.')+
    card('Assignment capacity',list(state.d.members.map(m=>{
      const open=state.d.tasks.filter(t=>t.assignee===m.id&&t.status!=='done');
      return row(m.name,`${open.length} / ${m.slots} slots · ${open.filter(overdue).length} overdue${m.active?'':' · inactive'}`,
        (open.length>m.slots?badge('overloaded'):'')+btn('Set capacity','capacity',m.id)+btn('View tasks','assigned',m.id));
    })));
}
function accountControls(m){
  return admin()&&m.id!==state.user.id?`<div class="actions">${btn(m.active?'Deactivate':'Reactivate',m.active?'pause':'restore',m.id)}${btn('Reset password','reset',m.id)}</div>`:'';
}
const labels={event:'Event',article:'Article',request:'Request',contact:'Lead',quote:'Quotation',income:'Income',expense:'Expense',rule:'Rule'};
function recordView(r,controls=''){
  const client=records('contact').find(c=>c.id===r.client);
  return row(`#${r.id} · ${r.title}`,[r.kind,r.stage,client?.title,r.cents?money(r.cents):'',r.dept,r.author,r.day?niceDate(r.day):'',r.decided_by?'Reviewed by '+r.decided_by:''].filter(Boolean).join(' · '),controls,r.body);
}
function decisions(){
  return header('Approvals','A different department lead or administrator must review each submission within their access scope.',btn('New request','request'))+
    card('Decision history',list(records('request','quote').map(r=>recordView(r,lead()&&r.owner!==state.user.id&&r.stage==='pending'?btn('Approve','approve',r.id)+btn('Reject','reject',r.id):''))));
}
function library(){
  return header('Knowledge base','Search department articles by title or content.',lead()?btn('Publish article','article'):'')+
    card('Articles','<input type="search" id="lookup" placeholder="Search articles">'+list(records('article').map(r=>recordView(r))));
}
document.addEventListener('input',ev=>{
  if(ev.target.id==='lookup')document.querySelectorAll('#page article').forEach(a=>a.hidden=!a.textContent.toLowerCase().includes(ev.target.value.toLowerCase()));
});
function sales(){
  return header('CRM & quotations','Convert a lead to a client before creating a quotation.',btn('New lead','contact')+btn('New quote','quote'))+
    '<div class="sections">'+card('Pipeline',list(records('contact').map(r=>recordView(r,['lead','qualified'].includes(r.stage)?
      (r.stage==='lead'?btn('Qualify','qualify',r.id):'')+btn('Convert to client','convert',r.id)+btn('Lost','lose',r.id):''))))+
    card('Quotations',list(records('quote').map(r=>recordView(r))),jump('Review','decisions'))+'</div>';
}
function finance(){
  const total=k=>records(k).reduce((s,r)=>s+r.cents,0);
  const income=total('income'),expense=total('expense');
  return header('Finance','All-time cash entries in PKR. Quotations are excluded.',btn('Record income','income')+btn('Record expense','expense'))+
    `<section class="pulse"><strong>Income ${money(income)}</strong><strong>Expenses ${money(expense)}</strong><strong>Net ${money(income-expense)}</strong></section>`+
    card('Ledger',list(records('income','expense').map(r=>recordView(r))));
}
function rules(){
  return header('Automations','Matching tasks generate in-app messages for department heads and admins on dashboard refresh.',btn('New rule','rule'))+
    card('Notification rules',list(records('rule').map(r=>row(r.title,r.dept+' · '+r.stage+' · '+(r.reviewer?'Paused':'Active'),btn(r.reviewer?'Enable':'Disable',r.reviewer?'enable':'disable',r.id)))));
}
function assistant(){
  return header('NOVA AI',state.d.cloud?'Sends your question, a scoped work summary and matching article excerpts to OpenAI.':'Local rules · Try blocked tasks, overdue work, decisions or article keywords.')+
    card('Operational briefing','<form id="ask">'+area('Question','question','',true)+'<button class="primary">Ask NOVA</button></form><div class="copy notice" id="answer" aria-live="polite"></div>');
}
document.addEventListener('submit',async ev=>{
  if(ev.target.id!=='ask')return;
  ev.preventDefault();
  const output=document.getElementById('answer'),button=ev.target.querySelector('button');
  button.disabled=true;
  output.textContent='Reviewing visible records…';
  try{
    const result=await api('assistant','POST',Object.fromEntries(new FormData(ev.target)));
    output.textContent=result.engine+'\n\n'+result.answer;
  }catch(err){output.textContent=err.message}finally{button.disabled=false}
});
const suitePages={board,calendar,inbox,planning,decisions,library,sales,finance,rules,assistant};
function createRecord(kind){
  const clients=records('contact').filter(r=>r.stage==='client');
  const cash=['income','expense','quote'].includes(kind);
  if(kind==='quote'&&!clients.length)return notify('Convert a lead to a client first.',true);
  let fields=select('Department','dept',deptOptions(),state.user.dept)+input(
    {contact:'Company or contact',rule:'Alert message'}[kind]||'Title','title');
  if(cash){
    const options=clients.map(c=>[c.id,c.title+' · '+c.dept]);
    if(kind!=='quote')options.unshift([0,'No client']);
    fields+=select('Client in selected department','client',options)+input('Amount (PKR)','amount','number','',true,'step="0.01" min="0.01"');
  }
  if(['event','contact','quote','expense','income'].includes(kind))
    fields+=input({contact:'Follow-up date',quote:'Valid until'}[kind]||'Date','day','date',kind==='contact'?'':state.d.date,kind!=='contact');
  fields+=kind==='rule'?select('When a task is','trigger',[['blocked','Blocked'],['today','Due today'],['overdue','Overdue']]):
    area(kind==='contact'?'Contact details and notes':'Details','body','',kind==='article');
  modalForm('New '+labels[kind].toLowerCase(),fields,'Save',async b=>{
    if(cash){
      b.cents=Math.round(Number(b.amount)*100);
      delete b.amount;
      b.client=Number(b.client)||null;
    }
    if(!b.day)delete b.day;
    await api('records','POST',{kind,...b});
    await after(labels[kind]+' saved.');
  });
}
document.addEventListener('click',async ev=>{
  const button=ev.target.closest('[data-op]');
  if(!button)return;
  const op=button.dataset.op,id=Number(button.dataset.id),value=Number(button.dataset.val);
  async function save(fields={}){
    await api('workflow','POST',{action:op,id,value,...fields});
    await after('Workspace updated.');
  }
  try{
    if(Object.hasOwn(labels,op))return createRecord(op);
    if(op==='reload')return await after('Up to date.');
    if(['next','prev','now'].includes(op)){
      monthOffset=op==='now'?0:monthOffset+(op==='next'?1:-1);
      return renderPage();
    }
    if(op==='assigned'){
      state.filter='all';
      state.search=state.d.members.find(m=>m.id===id).name;
      return await navigate('tasks');
    }
    if(op==='read')return await save({text:state.d.notices[id].key});
    if(op==='reset')return modalForm('Reset password',input('Temporary password','text','password','',true,'minlength="12" maxlength="128" autocomplete="new-password"'),'Reset and sign out',save);
    if(op==='capacity')return modalForm('Set workload limit',input('Concurrent tasks','value','number',state.d.members.find(m=>m.id===id).slots,true,'min="0" max="100"'),'Save',save);
    if(op==='link'){
      const options=state.d.tasks.filter(t=>t.id!==id).map(t=>[t.id,t.project_name+' · '+t.title]);
      if(!options.length)return notify('Create a second task first.',true);
      return modalForm('Add prerequisite',select('Complete this task first','value',options),'Link',save);
    }
    if(['approve','reject','pause','restore','lose','convert'].includes(op)){
      const target=['pause','restore'].includes(op)?state.d.members.find(m=>m.id===id).name:state.d.records.find(r=>r.id===id).title;
      return modalForm('Confirm '+op,`<p>${e(target)}</p>`,'Confirm',save);
    }
    button.disabled=true;
    await save();
  }catch(err){notify(err.message,true)}finally{button.disabled=false}
});
(async()=>{try{state.user=await api('me');await initialize()}catch(err){loginView()}})();
