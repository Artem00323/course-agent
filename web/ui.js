const $ = s => document.querySelector(s);
const chat = $('#chat'), input = $('textarea'), steps = $('#steps');
let session, busy, turn;
function add(parent, tag, text='', cls='') {
  const node=document.createElement(tag);
  node.className=cls;
  node.textContent=text;
  parent.append(node);
  return node;
}
function state(value) {
  busy=value;
  $('#send').disabled=busy || !input.value.trim() || !session;
  $('#reset').disabled=busy;
  document.querySelectorAll('#starters button,#chat button').forEach(b=>b.disabled=busy);
}
async function request(data) {
  const response=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  if (!response.ok) throw Error('Сервер недоступен. Проверьте подключение.');
  const result=await response.json();
  if (result.error) throw Error(result.error);
  return result;
}
async function reset(){
  state(true);
  try{
    const r=await request({});
    session=r.session;
    $('#model').textContent={apple:'Apple Foundation Models',local:'Локальный классификатор',api:'Chat Completions'}[r.backend];
    turn=0;
    steps.textContent='Отправьте сообщение, чтобы увидеть вызовы инструментов, время и токены.';
    chat.replaceChildren();
    input.value='';
    $('#welcome').hidden=false;
  }catch(e){$('#model').textContent='Нет связи';add(chat,'div',e.message,'msg')}
  finally{state(false)}
}
const labels={plan:'Выбор действия',refine:'Уточнение намерения',lookup:'Поиск заказа',check:'Проверка правил',confirm:'Ожидание согласия',commit:'Проверка и запись',cancel:'Отмена',block:'Защита запроса',resume:'Продолжение запроса',clarify:'Уточнение данных',search:'Поиск по документам',support:'Перенаправление'};
function trace(t){
  if(!turn) steps.replaceChildren();
  const box=document.createElement('article');
  steps.prepend(box);
  add(box,'b','Ответ '+(++turn)+' · '+t.ms.toFixed(1)+' мс');
  add(box,'div','Токены  ↑ '+t.tokens[0]+'   ↓ '+t.tokens[1]);
  for(const s of t.steps){
    add(box,'code',s.tool+'()');
    add(box,'div',[labels[s.tool],s.action,s.order,s.source,s.section,s.count!=null?'найдено '+s.count:null,s.allowed!=null?(s.allowed?'разрешено':'отказ'):null,s.evidence_repaired?'источник перепроверен':null].filter(Boolean).join(' · '));
  }
  $('aside').scrollTop=0;
}
function action(parent,label,q,cls=''){
  add(parent,'button',label,cls).onclick=()=>ask(q);
}
function show(node,r){
  const last=r.trace.steps.at(-1);
  if(last.tool==='lookup' && last.count){
    node.textContent='Ваши заказы';
    for(const line of r.answer.split('\n')){
      const [id,title,status,price,progress]=line.split(' · ');
      const card=add(node,'div','','order'), info=add(card,'div');
      add(info,'b',title);
      add(info,'small',[id,status,price,progress].join(' · '));
      if(status==='оплачен'){
        const buttons=add(card,'div','','actions');
        action(buttons,'Возврат','Верни деньги '+id);
        action(buttons,'Сертификат','Выдай сертификат '+id);
      }
    }
  }else if(r.pending){
    node.textContent=r.answer.split('. Введите')[0]+'. Подтвердить действие?';
    const bar=add(node,'div','','actions');
    action(bar,'Подтвердить','подтверждаю','yes');
    action(bar,'Отменить','отмена');
  }else node.textContent=r.answer;
}
async function ask(text){
  if(busy || !session || !text.trim())return;
  state(true);
  $('#welcome').hidden=true;
  input.value='';
  chat.querySelectorAll('.actions').forEach(el=>el.remove());
  add(chat,'div',text,'msg me');
  const reply=add(chat,'div','Проверяю…','msg bot');
  reply.scrollIntoView();
  try{
    const result=await request({session,text});
    trace(result.trace);
    show(reply,result);
  }catch(e){reply.textContent='Не удалось получить ответ. '+e.message}
  finally{state(false);reply.scrollIntoView({block:'start'});input.focus({preventScroll:true})}
}
$('#toggle').onclick=$('#close').onclick=()=>{
  const pane=$('aside');
  pane.hidden=!pane.hidden;
  $('#toggle').setAttribute('aria-expanded',String(!pane.hidden));
};
document.querySelectorAll('[data-q]').forEach(b=>b.onclick=()=>ask(b.dataset.q));
$('form').onsubmit=e=>{e.preventDefault();ask(input.value.trim())};
input.oninput=()=>state(busy);
input.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();ask(input.value.trim())}};
$('#reset').onclick=reset;
reset();
