const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const context=vm.createContext({document:{getElementById:()=>({}),addEventListener(){}},fetch:()=>new Promise(()=>{}),assert});
for(const file of ['app','suite','agents'])vm.runInContext(fs.readFileSync('static/'+file+'.js','utf8'),context);
vm.runInContext(`
for(const role of ['admin','head','member']){
  state.user={id:1,name:'Viewer',role};
  state.d={user:state.user,date:'2026-01-01',members:[{id:2,name:'Test',slots:2}],counts:{},projects:[],tasks:[],notices:[],records:[]};
  for(const renderView of Object.values(suitePages))assert.ok(renderView().length);
  state.d.tasks=[{id:1,title:'<script>',needs:[],status:'todo',due_date:state.d.date}];
  state.d.records=Object.keys(labels).map((kind,id)=>({id,kind,title:'<script>',stage:'pending',day:state.d.date}));
  state.d.workforce={agents:[{name:'ATLAS',focus:'<script>',level:3,times:'08:30'}],personal:'ATLAS',provider:'Local rules',notes:[{agent:'ATLAS',kind:'chat',body:'<script>',created:'2026-01-01'}],runs:[{agent:'ATLAS',id:1,slot:'08:30',summary:'<script>',created:'2026-01-01'}],jobs:[{id:1,state:'proposed',message:'<script>',updated:'2026-01-01'}]};
  for(const renderView of [overview,team,...Object.values(suitePages)])assert.ok(!renderView().includes('<script>'));
  assert.equal(allowedPage('finance'),role==='admin');
  assert.equal(allowedPage('sales'),role!=='member');
  render();
}
`,context);
