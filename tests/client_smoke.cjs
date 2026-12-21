// Execute the actual client code with a minimal in-memory DOM and socket adapter.
// This tests state changes and HTML escaping. It does not measure CSS layout.
const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
const markup=fs.readFileSync('static/index.html','utf8');
const elements={};
function element(dataset={}){
  return {dataset,style:{},classList:{toggle(){}},setAttribute(){},querySelector(){return element()},
    innerHTML:'',textContent:'',scrollTop:0,scrollHeight:0,clientHeight:0};
}
for(const [,id] of markup.matchAll(/ id="([^"]+)"/g)) elements[id]=element();
const selectors={};
for(const name of ['i','value','tab']){
  selectors['[data-'+name+']']=[...markup.matchAll(new RegExp('data-'+name+'="([^"]+)"','g'))].map(m=>element({[name]:m[1]}));
}
const s={batting:'India',innings:1,game:1,seq:1,overBalls:['4'],rate:24,overs:'0.1',runs:4,wickets:0,
  batters:{'R. Sharma':{runs:4,balls:1}},bowlers:{},previous:null};
const b={seq:1,game:1,innings:1,legal:true,over:1,ball:1,event:'4',total:4,wickets:0,commentary:'Bowler to Batter, Four!'};
const data={state:s,window:{game:1,innings:1,over:2},balls:[b],teams:['India','Australia'],chat:[],summaries:[],leaderboard:[]};
let ws;
const context={
  document:{getElementById:id=>{assert.ok(elements[id],id);return elements[id]},querySelectorAll:k=>selectors[k]||[]},
  window:{addEventListener(){}},navigator:{},location:{href:'http://localhost:8000/'},
  WebSocket:class {constructor(url){ws=this;this.url=url}},URL,AbortSignal,
  fetch:async()=>({ok:true,json:async()=>structuredClone(data)}),
  localStorage:{getItem(){return null},removeItem(){},setItem(){}}, setTimeout,clearTimeout,console
};
vm.runInNewContext(fs.readFileSync('static/app.js','utf8'),context);
setImmediate(()=>{
  assert.equal(ws.url.searchParams.get('since'),'1');
  const send=x=>ws.onmessage({data:JSON.stringify(x)});
  send({type:'sync',...structuredClone(data)});
  assert.equal(elements.status.textContent,'LIVE');
  assert.match(elements.teams.innerHTML,/4\/0/);
  send({...b,seq:2,type:'ball',state:{...s,seq:2,runs:8},window:data.window});
  assert.match(elements.teams.innerHTML,/8\/0/);
  send({type:'chat',message:{id:1,name:'X',text:'<svg>',ts:1}});
  assert.match(elements.messages.innerHTML,/&#60;svg&#62;/);
  selectors['[data-tab]'][1].onclick();
  assert.match(elements.card.innerHTML,/Sharma/);
  selectors['[data-value]'][0].onclick();
  assert.equal(elements.lock.disabled,false);
  console.log('Client smoke passed including sync, live score, escaping, scorecard and bucket selection.');
});
