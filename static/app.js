'use strict';
const $ = id => document.getElementById(id);
const all = selector => [...document.querySelectorAll(selector)];
const icons = {
  radio:'M9 9a4.3 4.3 0 0 0 0 6m6-6a4.3 4.3 0 0 1 0 6M6 5a9 9 0 0 0 0 14M18 5a9 9 0 0 1 0 14M12 12h.01',
  cup:'M6 4h12v5a6 6 0 0 1-12 0ZM6 6H2q0 6 5 6m11-6h4q0 6-5 6M12 15v5m-5 0h10',
  bell:'M5 10a7 7 0 0 1 14 0q0 5 2 7H3q2-2 2-7M10 21h4',
  target:'M21 12a9 9 0 1 1-9-9m5 9a5 5 0 1 1-5-5m0 5 9-9m-4 4V4l3-3v3h3l-3 3Z',
  info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 11v5m0-9v.1',
  chat:'M21 11a9 9 0 0 1-13 8L3 21l1-6a9 9 0 1 1 17-4ZM8 11h.1m4 0h.1m4 0h.1',
  spark:'M10 4q1 9 9 9-8 1-9 9-1-8-8-9 7-1 8-9Zm9-3v6m-3-3h6',
  mic:'M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0ZM5 11a7 7 0 0 0 14 0m-7 7v4m-3 0h6',
  send:'M3 3 22 12 3 21 6 12Zm3 9h16',
  x:'M6 6l12 12M18 6 6 18'
};
all('[data-i]').forEach(el => el.innerHTML = `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${icons[el.dataset.i]}"/></svg>`);
const safe = v => String(v).replace(/[&<>"']/g, c => '&#'+c.charCodeAt(0)+';');
const empty = (title,desc='') => `<div class="empty"><b>${title}</b>${desc}</div>`;
const base = '/api/matches/demo/';
let session = JSON.parse(localStorage.getItem('session') || 'null');
let data, live = false, socket, reconnect, toastTimer, retry = 750;
let picks = [], selection = '', windowKey = '', pending = false;
let alerts = localStorage.getItem('wickets') === 'yes';
let page = 'feed';
function toast(text) {
  clearTimeout(toastTimer);
  $('toast').textContent = text;
  $('toast').hidden = false;
  toastTimer = setTimeout(() => $('toast').hidden = true,4000);
}
async function api(path, body) {
  const headers = {'Content-Type':'application/json'};
  if (session) headers.Authorization = 'Bearer '+session.token;
  const r = await fetch(path.startsWith('/') ? path : base+path, {
    method:body ? 'POST':'GET',body:body ? JSON.stringify(body):undefined,headers,signal:AbortSignal.timeout(9000)
  });
  const result = await r.json();
  if (!r.ok) {
    if (r.status===401 && session) setSession(null);
    throw Error(result.error || 'Request failed');
  }
  return result;
}

const flags = [
  '<rect width="40" height="28" fill="white"/><path fill="#ff9933" d="M0 0h40v9.3H0Z"/><path fill="#0b963f" d="M0 18.7h40V28H0Z"/><circle cx="20" cy="14" r="3.8" stroke="#19268d" fill="none"/><circle cx="20" cy="14" r="2.3" stroke="#19268d" stroke-width="3" stroke-dasharray=".45 .55" fill="none"/>',
  '<rect width="40" height="28" fill="#082581"/><path d="M0 0l19 13m0-13L0 13M0 6.5h19M9.5 0v13" stroke="white" stroke-width="3"/><path d="M0 6.5h19M9.5 0v13" stroke="#ed3347" stroke-width="2"/><g fill="white">'+[[10,20,4],[29,5,2],[24,12,2],[36,10,2],[30,22,2],[32,15,1]].map(([x,y,r])=>`<path transform="translate(${x} ${y}) scale(${r/4})" d="M0-4 1-1 4-2 2 1 3 4 0 2-3 4-2 1-4-2-1-1Z"/>`).join('')+'</g>'
];
function team(index, score, current) {
  return `<div class="team ${current?'':'quiet'}"><span class="flag"><svg aria-hidden="true" width="40" height="28" viewBox="0 0 40 28">${flags[index]}</svg></span>
  <span class="name">${data.teams[index]}</span>${score ? `<span class="score">${score.runs}/${score.wickets}</span><small>(${score.overs} ov)</small>`:'<span class="wait">Yet to bat</span>'}</div>`;
}
function chip(e) {
  return `<span class="ball ${e?'e'+e:'blank'}" aria-label="${({W:'Wicket',Wd:'Wide',Nb:'No ball'})[e] || (e?e+' runs':'To come')}">${e||''}</span>`;
}
function score() {
  const s = data.state;
  $('match').textContent = 'T10 · Match '+s.game;
  $('teams').innerHTML = team(s.innings-1,s,true)+team(2-s.innings,s.previous,false);
  const chase = s.target ? `<b>Target ${s.target}</b> · Australia need ${s.target-s.runs} from ${60-s.legal} balls` : '<b>1st innings</b> · India batting';
  $('context').innerHTML = s.result || (s.ended ? 'Innings break · Target '+(s.runs+1) : chase + (s.freeHit?' · Free hit':''));
  $('dots').innerHTML = s.overBalls.map(chip).join('') + chip('').repeat(Math.max(0,6-s.overBalls.filter(e=>!['Wd','Nb'].includes(e)).length));
  $('total').textContent = s.overRuns+(s.overRuns===1?' run':' runs');
  $('crr').innerHTML = `CRR <b>${s.rate.toFixed(2)}</b>`;
}
function feed() {
  const scroll = $('feed').scrollTop, height = $('feed').scrollHeight;
  $('feed').innerHTML = data.balls.slice().reverse().map((b,i)=>{
    const [pair,...rest] = b.commentary.split(', ');
    const delivery = b.legal ? (b.over-1)+'.'+b.ball : b.overs;
    const newer=data.balls[data.balls.length-i];
    const boundary=newer && (newer.game!==b.game || newer.innings!==b.innings)
      ? `<div class="divider">Match ${b.game} · ${data.teams[b.innings-1]} innings</div>` : '';
    return boundary+`<article class="event"><time>${delivery}</time>${chip(b.event)}
      <div><strong>${safe(pair)}</strong><p>${safe(rest.join(', '))}</p></div>
      <em>${b.innings===1?'IND':'AUS'} ${b.total}/${b.wickets}</em></article>`;
  }).join('') || empty('Waiting for the first ball');
  if(scroll>5) $('feed').scrollTop = scroll+$('feed').scrollHeight-height;
}
function table(columns, rows) {
  return '<table><thead><tr>'+columns.map(c=>'<th>'+c+'</th>').join('')+'</tr></thead><tbody>'+
    rows.map(row=>'<tr>'+row.map(v=>'<td>'+safe(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
}
function card() {
  $('card').innerHTML = [data.state,data.state.previous].filter(Boolean).map(s=>{
    const batting = Object.entries(s.batters).map(([name,b])=>[name+(name===s.onStrike?' *':b.out?' (out)':''),b.runs,b.balls,b.fours,b.sixes,b.balls?(100*b.runs/b.balls).toFixed(1):'–']);
    const bowling = Object.entries(s.bowlers).map(([name,b])=>[name,Math.floor(b.legal/6)+'.'+b.legal%6,b.runs,b.wickets,b.legal?(6*b.runs/b.legal).toFixed(2):'–']);
    return `<h3>${s.batting} · ${s.runs}/${s.wickets} (${s.overs} ov)</h3>`+
      table(['Batting','R','B','4s','6s','SR'],batting)+table(['Bowling','O','R','W','Econ'],bowling);
  }).join('');
}
function recaps() {
  $('recap').innerHTML = data.summaries.map(v=>`<section><div class="small">MATCH ${v.game} · INNINGS ${v.innings}</div><h3>${v.team} · ${v.score} (${v.overs} ov)</h3><b>${safe(v.result||v.heading||'Three highlights')}</b>${v.highlights.map(h=>'<p>'+safe(h)+'</p>').join('')}</section>`).join('') || empty('No completed innings yet','Three highlights will appear after each innings.');
}
function details() {
  if (data) ({feed,recap:recaps,card,ask:()=>{}})[page]();
}
all('[data-tab]').forEach(button => button.onclick = () => {
  page = button.dataset.tab;
  all('[data-tab]').forEach(b=>{
    const active = b===button;
    b.classList.toggle('active',active);
    b.setAttribute('aria-pressed',active);
    $(b.dataset.tab).hidden = !active;
  });
  details();
});
function messages() {
  const box = $('messages');
  const follow = box.scrollHeight-box.clientHeight-box.scrollTop < 50;
  box.innerHTML = data.chat.map(m=>`<div class="message"><div class="avatar">${safe(m.name[0].toUpperCase())}</div><div><b>${safe(m.name)}</b><small>${new Date(m.ts).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})}</small><div>${safe(m.text)}</div></div></div>`).join('') ||
    empty('Start the conversation','Be the first to cheer for your team.');
  if(follow) box.scrollTop = box.scrollHeight;
}
function prediction() {
  if(!data) return;
  const w = data.window;
  const key = w && [w.game,w.innings,w.over].join('/');
  if(key!==windowKey){ selection=''; windowKey=key; }
  const existing = picks.find(p=>[p.game,p.innings,p.over].join('/')===key);
  const closed = !!existing || !w || !live || pending;
  $('prompt').textContent = w ? `How many runs in over ${w.over} for ${data.teams[w.innings-1]}?` : 'Final over · Picks reopen next match';
  all('[data-value]').forEach(b=>{
    b.disabled = closed;
    b.setAttribute('aria-pressed', b.dataset.value===(existing?.bucket||selection));
  });
  $('lock').disabled = closed || !selection;
  $('lock').textContent = existing ? 'Prediction locked ✓' : !live ? 'Waiting for live score' : pending ? 'Saving…':'Lock prediction';
  const prev = picks.find(p=>p.points!==null);
  $('pickInfo').textContent = prev ? `Last scored pick · ${data.teams[prev.innings-1]} over ${prev.over} · +${prev.points} pts` : '';
}
all('[data-value]').forEach(b=>b.onclick=()=>{selection=b.dataset.value;prediction()});
async function getPicks(){
  if(!session) return;
  const owner=session;
  try {
    const result=await api('predictions');
    if(owner===session){picks=result.predictions;prediction()}
  } catch(e){toast(e.message)}
}
$('lock').onclick = async()=>{
  if(!session) return signIn();
  pending=true;
  prediction();
  try {
    const pick=await api('predictions',{...data.window,bucket:selection});
    picks.unshift(pick);
    toast('Prediction locked for over '+pick.over);
  } catch(e){toast(e.message);getPicks()}
  finally {pending=false;prediction()}
};
function modal(title,html) {
  $('title').textContent=title;
  $('content').innerHTML=html;
  if(!$('modal').open) $('modal').showModal();
}
$('close').onclick=()=>$('modal').close();
$('rules').onclick=()=>modal('How predictions work','<p>Choose the next over’s total, including extras. Lock once before its first delivery, even if that delivery is a wide or no-ball.</p><p><b>10 points</b> for the right range, <b>3</b> for a neighbouring range and <b>0</b> otherwise. A shortened final over counts. Unplayed overs are void.</p>');
function rankings(){
  const board=data?.leaderboard||[];
  modal('Leaderboard','<p>Top fans across demo matches · Updated after every over</p>'+(board.length ?
    table(['Fan','Played','Exact','Pts'], board.map((v,i)=>[(i+1)+'. '+v.name+(v.id===session?.user.id?' (you)':''),v.played,v.correct,v.points])) : empty('No scores yet','Lock a prediction to join the board.')));
}
$('board').onclick=rankings;
$('home').onclick=()=>{window.scrollTo(0,0);all('[data-tab]')[0].click()};
function setSession(value){
  session=value;
  if(value) localStorage.setItem('session',JSON.stringify(value));
  else localStorage.removeItem('session');
  $('account').textContent=session?session.user.name.slice(0,14):'Sign in';
  picks=[];
  prediction();
  getPicks();
}
function signIn(create=false){
  modal(create?'Create account':'Sign in',`<p>Join fan chat and earn points for your predictions.</p>
    <form id="auth">
    ${create?'<label>Display name<input name="name" autocomplete="nickname" maxlength="36" required></label>':''}
    <label>Email<input name="email" type="email" autocomplete="email" required></label>
    <label>Password<input name="password" type="password" minlength="8" autocomplete="${create?'new':'current'}-password" required placeholder="At least 8 characters"></label>
    <div id="error" role="alert"></div>
    <button class="primary">${create?'Create account':'Sign in'}</button></form>
    <button id="switch">${create?'Already registered? Sign in':'New here? Create account'}</button>`);
  $('switch').onclick=()=>signIn(!create);
  $('auth').onsubmit=async e=>{
    e.preventDefault();
    const btn=e.target.querySelector('button');
    btn.disabled=true;
    try{
      setSession(await api('/api/auth/'+(create?'signup':'login'),Object.fromEntries(new FormData(e.target))));
      $('modal').close();
      toast('Signed in as '+session.user.name);
    }catch(err){if($('error')) $('error').textContent=err.message}
    finally{btn.disabled=false}
  };
}
$('account').onclick=()=>{
  if(!session) return signIn();
  modal(session.user.name,`<p>${safe(session.user.email)} · ${session.user.role}</p><button class="primary" id="logout">Sign out</button>`);
  $('logout').onclick=async()=>{
    try{await api('/api/auth/logout',{})}catch(e){toast(e.message)}
    setSession(null);
    $('modal').close();
  };
};
$('talk').onsubmit=async e=>{
  e.preventDefault();
  if(!session) return signIn();
  const input=e.target.querySelector('input'), btn=e.target.querySelector('button');
  btn.disabled=true;
  try{await api('chat',{text:input.value});input.value='';input.focus()}
  catch(err){toast(err.message)}
  finally{btn.disabled=false}
};
const question=$('question').querySelector('input');
all('.choices button').forEach(b=>b.onclick=()=>{question.value=b.textContent;$('question').requestSubmit()});
let requestNumber=0;
$('question').onsubmit=async e=>{
  e.preventDefault();
  const text=question.value, id=++requestNumber;
  $('answer').textContent='Checking the scorecard…';
  try{
    const result=await api('ask',{question:text});
    if(id===requestNumber) $('answer').innerHTML=`<b>${safe(text)}</b><p>${safe(result.answer)}</p><span class="small">Through delivery #${result.seq} · ${result.source==='model'?'AI-assisted':'Scorecard rules'}</span>`;
  }catch(err){$('answer').textContent=err.message}
};
const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
if(Speech){
  $('mic').hidden=false;
  $('mic').onclick=()=>{
    const speech=new Speech();
    speech.lang='en-IN';
    speech.onresult=e=>{question.value=e.results[0][0].transcript;$('question').requestSubmit()};
    speech.onerror=()=>toast('Voice unavailable. Type your question instead.');
    speech.onend=()=>$('mic').classList.remove('on');
    $('mic').classList.add('on');
    speech.start();
  };
}
if('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(()=>toast('Offline mode unavailable.'));
function alertButton(){
  $('bell').classList.toggle('on',alerts);
  $('bell').setAttribute('aria-pressed',alerts);
  $('bell').setAttribute('aria-label',alerts?'Disable wicket alerts':'Enable wicket alerts');
}
$('bell').onclick=async()=>{
  if(!('Notification' in window) || !navigator.serviceWorker) return toast('Notifications need a supported HTTPS browser.');
  alerts=!alerts && await Notification.requestPermission()==='granted';
  localStorage.setItem('wickets',alerts?'yes':'no');
  alertButton();
  toast(alerts?'Wicket alerts on while the match is open':'Wicket alerts off');
};
function connection(ok){
  live=ok;
  $('notice').hidden=ok;
  $('notice').textContent=data ? 'Connection lost · Showing saved score. Reconnecting…':'Connecting to the match…';
  $('status').classList.toggle('live',ok);
  $('status').textContent=ok?'LIVE':'OFFLINE';
  $('chatState').textContent=ok?'Live':'Offline';
  $('talk').querySelector('button').disabled=!ok;
  prediction();
}
function save(){
  // Offline scorecard contains no fan messages, credentials or leaderboard.
  const {chat,leaderboard,...rest}=data;
  localStorage.setItem('score',JSON.stringify({...rest,chat:[],leaderboard:[]}));
}
function render(){
  score(); details(); messages(); prediction();
  $('scope').textContent=(data.ai?'AI-assisted':'Scorecard mode')+' · Answers use recorded deliveries only.';
}
function receive(event){
  const e=JSON.parse(event.data);
  if(e.type==='ball'){
    if(e.seq<=data.state.seq) return;
    if(e.seq!==data.state.seq+1){socket.close();return}
    data.balls.push({...e,state:undefined,window:undefined});
    data.balls=data.balls.slice(-50);
    if(e.state){
      Object.assign(data,{state:e.state,window:e.window});
      score();details();prediction();save();
      if(e.wicket && alerts && live) navigator.serviceWorker.ready.then(reg=>reg.showNotification('Wicket! '+e.batter,{body:e.commentary,icon:'/icon.svg'})).catch(()=>{});
    } else {
      // Replay messages are compact. The sync frame carries the complete scorecard.
      data.state.seq=e.seq;
    }
  } else if(e.type==='sync'){
    if(e.state.seq < data.state.seq) {
      data=null; socket.close(); return;
    }
    Object.assign(data,e);
    connection(true);render();getPicks();save();retry=750;
  } else if(e.type==='commentary'){
    const b=data.balls.find(b=>b.seq===e.seq);
    if(b){b.commentary=e.commentary;details()}
  } else if(e.type==='chat'){
    if(!data.chat.some(m=>m.id===e.message.id)){
      data.chat.push(e.message);data.chat=data.chat.slice(-50);messages();
    }
  } else if(e.type==='leaderboard'){
    data.leaderboard=e.leaderboard;
    if($('modal').open && $('title').textContent==='Leaderboard') rankings();
    getPicks();
  } else if(e.type==='summary'){
    data.summaries=[e.summary,...data.summaries.filter(v=>v.game!==e.summary.game || v.innings!==e.summary.innings)].slice(0,4);
    details();save();
  }
}
function later(){
  connection(false);clearTimeout(reconnect);
  reconnect=setTimeout(connect,retry);
  retry=Math.min(8000,retry*1.7);
}
async function connect(){
  clearTimeout(reconnect);
  if(socket && socket.readyState<2) return;
  if(!data){
    try {data=await api('state');render();save()}
    catch(e){
      data=JSON.parse(localStorage.getItem('score')||'null');
      if(data) render();
      later();
      if(!data) $('notice').textContent='Can’t reach the server. Retrying…';
      return;
    }
  }
  const url=new URL('/ws',location.href);
  url.protocol=location.protocol==='https:'?'wss:':'ws:';
  url.search='?matchId=demo&sync=1&since='+data.state.seq;
  socket=new WebSocket(url);
  socket.onmessage=receive;
  socket.onclose=later;
}
window.addEventListener('online',connect);
window.addEventListener('offline',()=>{socket?.close();connection(false)});
setSession(session);alertButton();connect();
