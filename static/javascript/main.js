const $m = document.getElementById('messages');
const $i = document.getElementById('msg');
const $b = document.getElementById('send');
const $clear = document.getElementById('clear');
const $theme = document.getElementById('theme');
const $btnHist = document.getElementById('btn-history');
const $drawer = document.getElementById('drawer');
const $drawerClose = document.getElementById('drawer-close');
const $histList = document.getElementById('hist-list');
const $histSearch = document.getElementById('hist-search');
const $histClear = document.getElementById('hist-clear');
const tpl = document.getElementById('bubble');

// Plantillas FDN (edítalas a gusto)
const STARTER_CARDS = [
  {
    q: "Buenas Prácticas",
    d: "Explora las mejores prácticas de FDN.",
    tag: "Estándares",
    img: "images/buenas_practicas.png"
  },
  {
    q: "Lecciones Aprendidas",
    d: "Aprende de las experiencias pasadas.",
    tag: "Lecciones",
    img: "images/lecciones_aprendidas.png"
  },
  {
    q: "Conocimientos Críticos",
    d: "Accede a conocimientos esenciales.",
    tag: "Conocimiento",
    img: "images/conocimiento_critico.png"
  },
  {
    q: "Gestión del Conocimiento",
    d: "Descubre cómo gestionamos el conocimiento.",
    tag: "Gestión",
    img: "images/gestion_conocimiento.png"
  }
];

function sourceHref(s) {
  // acepta string o {url,label}
  if (typeof s === 'string') return s;
  if (s && typeof s === 'object') return s.url || '#';
  return '#';
}

function sourceLabel(s) {
  // Usa label si viene; si es URL toma el filename; si no, el último segmento
  const raw = (typeof s === 'string') ? s : (s.label || s.url || '');
  try {
    const u = new URL(raw);
    const file = decodeURIComponent(u.pathname.split('/').pop() || '');
    const base = file || u.hostname.replace(/^www\./,'');
    // quita extensión para que se vea más limpio
    const nice = base.replace(/\.[a-z0-9]{2,5}$/i, '');
    return nice.length > 40 ? nice.slice(0,37) + '…' : nice;
  } catch {
    const base = decodeURIComponent(String(raw).split('/').pop() || String(raw));
    return base.length > 40 ? base.slice(0,37) + '…' : base;
  }
}



function getGreeting(){
  const h = new Date().getHours();
  if (h < 12) return "¡Buenos días!";
  if (h < 19) return "¡Buenas tardes!";
  return "¡Buenas noches!";
}

function getIntroHTML(){
  return `
    <div class="hero">
      <h2><span>Te damos la Bienvenida a tu Gestor de Conocimiento</span></h2>
      <p>
El cual es un asistente que te facilitará la búsqueda de información y respuestas relacionadas con nuestros diferentes procesos, proyectos, conocimientos y experiencias.</p>
      <p>
Te invitamos a utilizarlo y ayudarnos a fortalecer su efectividad y valor proponiendo al correo dmejia@fdn.com.co los diferentes temas que te gustaría poder consultar y obtener información valiosa para tu trabajo.</p>
      <p>
¡Compartir el conocimiento, es crecer juntos!</p>
    </div>
  `;
}



function renderStarter(){
  const s = document.getElementById('starter');
  if(!s) return;

  const intro = s.querySelector('.starter-intro');
  if (intro) intro.innerHTML = getIntroHTML();

  const grid = s.querySelector('.starter-grid');
  if(!grid) return;

  grid.innerHTML = '';
  STARTER_CARDS.forEach(({q,d,tag,img})=>{
    const btn = document.createElement('button');
    btn.className = 'tcard -with-img';
    btn.type = 'button';
    btn.innerHTML = `
      <div class="tcard-img" style="${img ? `background-image:url('${img}')` : ''}"></div>
      <div class="tcard-body">
        <h3>${q}</h3>
        <p>${d}</p>
        <span class="tag">${tag}</span>
      </div>
    `;
    btn.addEventListener('click', ()=> useTemplate(q));
    grid.appendChild(btn);
  });
}


function ensureStarter(){
  let s = document.getElementById('starter');
  if (!s) {
    s = document.createElement('div');
    s.id = 'starter';
    s.className = 'starter';
    s.innerHTML = `
      <div class="starter-intro" id="starter-intro"></div>
      <div class="starter-grid"></div>
    `;
    document.getElementById('messages').appendChild(s);
  }
  renderStarter();
  s.classList.remove('hidden');
}

function useTemplate(text){
  $i.value = text;
  $i.focus();
  // coloca el cursor al final
  const len = $i.value.length;
  $i.setSelectionRange(len, len);
}

function hideStarter(){ document.getElementById('starter')?.classList.add('hidden'); }
function showStarter(){ document.getElementById('starter')?.classList.remove('hidden'); }

/* =========================
   THEME handling
   ========================= */
const THEME_KEY = 'ui.theme'; // 'light' | 'dark' | 'auto'
//localStorage.setItem('ui.theme', 'light');
//document.documentElement.setAttribute('data-theme','light');
function applyTheme(val){
  document.documentElement.setAttribute('data-theme', val);
}
function toggleTheme(){
  const current = localStorage.getItem(THEME_KEY) || 'auto';
  const next = current === 'light' ? 'dark' : current === 'dark' ? 'auto' : 'light';
  localStorage.setItem(THEME_KEY, next);
  applyTheme(next);
}
(function initTheme(){
  const saved = localStorage.getItem(THEME_KEY) || 'auto';
  applyTheme(saved);
})();
$theme.addEventListener('click', toggleTheme);

/* =========================
   MARKDOWN helper
   ========================= */
function md(html){
  const raw = marked.parse(html, { breaks:true, gfm:true });
  return DOMPurify.sanitize(raw);
}

/* =========================
   CHAT UI
   ========================= */
function bubble(text, who='bot', sources=[]){
  const node = tpl.content.firstElementChild.cloneNode(true);
  node.classList.toggle('you', who==='you');
  node.querySelector('.avatar').textContent = who==='you' ? '🧑' : '🤖';
  node.querySelector('.content').innerHTML = md(text);
  const $s = node.querySelector('.sources');
  if (sources?.length){
    sources.forEach(s=>{
      const a = document.createElement('a');
      a.className = 'pill link';
      a.href = sourceHref(s);
      // abre en pestaña nueva si es http(s)
      if (a.href.startsWith('http')) {
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
      }
      a.title = (typeof s === 'string') ? s : (s.label || s.url || '');
      a.textContent = sourceLabel(s);
      $s.appendChild(a);
    });
  }
  $m.appendChild(node);
  $m.scrollTop = $m.scrollHeight;
  return node;
}
function setTyping(on){
  if(on){
    const n = bubble('_escribiendo…_', 'bot');
    n.classList.add('typing');
    n.dataset.typing = '1';
  } else {
    const last = [...$m.querySelectorAll('.msg')].reverse().find(el=>el.dataset.typing==='1');
    if (last) last.remove();
  }
}

/* =========================
   HISTORIAL (localStorage)
   ========================= */

const DRAWER_WIDTH = 380;          // debe coincidir con --drawer-w
const PUSH_THRESHOLD = 800;       // px: ancho mínimo del área de chat para empujar (ajústalo)

const HISTORY_KEY = 'chat.history.v1'; // [{q,a,ts,sources}]
function loadHist(){
  try { return JSON.parse(localStorage.getItem(HISTORY_KEY) || '[]'); }
  catch { return []; }
}
function saveHist(arr){
  localStorage.setItem(HISTORY_KEY, JSON.stringify(arr.slice(-200))); // tope 200
}
function addHist(q,a,sources){
  const arr = loadHist();
  arr.push({ q, a, sources: sources||[], ts: Date.now() });
  saveHist(arr);
}
function filterHist(term){
  term = (term||'').toLowerCase();
  return loadHist().filter(item =>
    item.q.toLowerCase().includes(term) || (item.a||'').toLowerCase().includes(term)
  );
}
function renderHist(list){
  $histList.innerHTML = '';
  list.slice().reverse().forEach(item=>{
    const li = document.createElement('li');
    li.className = 'hist-item';
    const q = document.createElement('p');
    q.className = 'q';
    q.textContent = item.q;
    const a = document.createElement('p');
    a.className = 'a';
    a.textContent = item.a;
    li.appendChild(q); li.appendChild(a);
    li.addEventListener('click', ()=>{
      // En el futuro: aquí podemos abrir el detalle o re-lanzar la pregunta
      $i.value = item.q;
      $i.focus();
      $drawer.classList.remove('open');
    });
    $histList.appendChild(li);
  });
}
function openDrawer(){
  renderHist(loadHist());
  document.body.classList.add('drawer-open');
  $drawer.classList.add('open');
}
function closeDrawer(){
  document.body.classList.remove('drawer-open');
  $drawer.classList.remove('open');
}
$btnHist.addEventListener('click', openDrawer);
$drawerClose.addEventListener('click', closeDrawer);
$histSearch.addEventListener('input', (e)=>{
  renderHist(filterHist(e.target.value));
});
$histClear.addEventListener('click', ()=>{
  localStorage.removeItem(HISTORY_KEY);
  renderHist([]);
});

/* =========================
   HISTORIAL desde Cosmos (/history) + fallback local
   ========================= */

// Estado en memoria para búsquedas en el drawer
let _histCache = []; // [{q,a,ts,sources,raw}]

function normalizeRemote(items){
  // Convierte los ítems de /history al formato que ya usa renderHist
  return (items||[]).map(it=>({
    q: it.user_message || it.q || "",
    a: it.assistant_answer || it.a || "",
    ts: it.ts || it.date || Date.now(),
    sources: it.search_urls || it.ai_sources || it.sources || [],
    raw: it
  }));
}

async function fetchRemoteHistory({limit=50, thread_id=null}={}){
  const params = new URLSearchParams();
  if (limit) params.set('limit', String(limit));
  if (thread_id) params.set('thread_id', thread_id);
  const url = '/history' + (params.toString() ? `?${params.toString()}` : '');
  const r = await fetch(url, { method:'GET' });
  if(!r.ok) throw new Error('HTTP '+r.status);
  const data = await r.json();
  return normalizeRemote(data.items);
}

// ⚠️ Reemplaza tu openDrawer actual por este (o llama a esta lógica dentro)
async function openDrawer(){
  document.body.classList.add('drawer-open');
  $drawer.classList.add('open');

  // Opcional: estado "cargando"
  $histList.innerHTML = '<li class="hist-item">Cargando historial…</li>';

  try{
    // 1) intenta remoto
    const items = await fetchRemoteHistory({ limit: 100 });
    if (items.length){
      _histCache = items;
      renderHist(_histCache);
      return;
    }
    // 2) si viene vacío, usa local
    _histCache = loadHist();
    renderHist(_histCache);
  }catch(e){
    // 3) si falla, usa local
    _histCache = loadHist();
    renderHist(_histCache);
  }
}

// Mantén tu closeDrawer como lo tienes
$btnHist.removeEventListener?.('click', openDrawer);
$btnHist.addEventListener('click', openDrawer);

// 🔎 Búsqueda sobre el caché actual (remoto o local)
$histSearch.addEventListener('input', (e)=>{
  const term = (e.target.value||'').toLowerCase();
  const filtered = (_histCache||[]).filter(item =>
    (item.q||'').toLowerCase().includes(term) || (item.a||'').toLowerCase().includes(term)
  );
  renderHist(filtered);
});

// “Borrar todo” seguirá limpiando solo localStorage.
// Si quieres limpiar Cosmos, necesitaríamos un endpoint DELETE/POST específico.
$histClear.addEventListener('click', ()=>{
  localStorage.removeItem(HISTORY_KEY);
  // Actualiza la vista solo si el origen visible era local
  if (!_histCache.length || 'q' in (_histCache[0]||{})) {
    _histCache = [];
    renderHist([]);
  }
});

/* =========================
   SEND
   ========================= */
async function send(){
  const text = $i.value.trim();
  if(!text) return;
  window.__last_user_q = text;
  hideStarter();            // <— NUEVO: ocultar templates al primer envío
  bubble(text, 'you');
  $i.value = '';
  $b.disabled = true;
  setTyping(true);
  try{
    const r = await fetch('/chat', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({message:text})
    });
    const data = await r.json();
    setTyping(false);
    bubble(data.answer, 'bot', data.sources || []);
    addHist(text, data.answer, data.sources || []);
  }catch(e){
    setTyping(false);
    const err = '❌ Error consultando al bot. Verifica el servidor.';
    bubble(err, 'bot');
    addHist(text, err, []);
  }finally{
    $b.disabled = false;
  }
}

/* =========================
   Wire-up básicos
   ========================= */
$b.addEventListener('click', send);
$i.addEventListener('keydown', (e)=>{
  if(e.key==='Enter' && !e.shiftKey){ e.preventDefault(); send(); }
});


$clear.addEventListener('click', async ()=>{
  // deshabilita el botón mientras hacemos reset
  $clear.disabled = true;
  setTyping(false);

  try{
    // 1) pide nuevo hilo al backend
    const r = await fetch('/reset', { method:'POST' });
    if(!r.ok) throw new Error('reset failed');
    const data = await r.json();

    // 2) limpia SOLO el UI (historial queda aparte)
    document.querySelectorAll('#messages .msg').forEach(n => n.remove());
    ensureStarter();

    // 3) (opcional) feedback visual
    bubble('Nuevo chat listo ✅', 'bot');

    // si quieres, podrías también limpiar el input
    $i.value = '';
  }catch(e){
    // limpiamos la vista igual, pero avisamos del error de hilo
    document.querySelectorAll('#messages .msg').forEach(n => n.remove());
    ensureStarter();
    bubble('⚠️ Limpié la vista, pero no pude crear un hilo nuevo. Intenta de nuevo.', 'bot');
  }finally{
    $clear.disabled = false;
  }
});

////////////////////////////////////////////////////////////////////////////////////////////////////

function isInitialLanding(){
  const starter = document.getElementById('starter');
  const hasMsgs = !!document.querySelector('#messages .msg');
  return !!starter && !starter.classList.contains('hidden') && !hasMsgs;
}

async function getSessionInfo(){
  try{
    const r = await fetch('/session');
    if(!r.ok) return {};
    return await r.json(); // {thread_id, sid}
  }catch{ return {}; }
}

function normalizeRemote(items){
  return (items||[]).map(it=>({
    q: it.user_message || it.q || "",
    a: it.assistant_answer || it.a || "",
    ts: it.ts || Date.now(),
    sources: it.search_urls || it.ai_sources || it.sources || [],
    thread_id: it.thread_id,
  }));
}

async function fetchRemoteHistory({limit=100, thread_id=null, scope=null}={}){
  const params = new URLSearchParams();
  if (limit) params.set('limit', String(limit));
  if (thread_id) params.set('thread_id', thread_id);
  else if (scope) params.set('scope', scope); // 'all'
  const url = '/history' + (params.toString() ? `?${params.toString()}` : '');
  const r = await fetch(url);
  if(!r.ok) throw new Error('HTTP '+r.status);
  const data = await r.json();
  return normalizeRemote(data.items);
}

// Reemplaza tu openDrawer por este
async function openDrawer(){
  document.body.classList.add('drawer-open');
  $drawer.classList.add('open');
  $histList.innerHTML = '<li class="hist-item">Cargando historial…</li>';

  try{
    const sess = await getSessionInfo();
    let items;
    if (isInitialLanding()){
      // Pantalla inicial → TODO el historial del usuario (sesión)
      items = await fetchRemoteHistory({ scope: 'all', limit: 300 });
    } else if (sess.thread_id){
      // Dentro del chat → solo turnos del thread actual
      items = await fetchRemoteHistory({ thread_id: sess.thread_id, limit: 200 });
    } else {
      // Fallback por si no hay thread en servidor
      items = await fetchRemoteHistory({ scope: 'all', limit: 200 });
    }
    _histCache = items;
    renderHist(_histCache);
  }catch(e){
    // Fallback a localStorage
    _histCache = loadHist();
    renderHist(_histCache);
  }
}

async function openDrawer(){
  document.body.classList.add('drawer-open');
  $drawer.classList.add('open');
  $histList.innerHTML = '<li class="hist-item">Cargando historial…</li>';

  try{
    const sess = await getSessionInfo();
    if (isInitialLanding()){
      // Landing → TODO
      const all = await fetchRemoteHistory({ scope: 'all', limit: 300 });
      _histCache = all;
      renderHist(all);
      return;
    }

    // En chat → Este chat + Relacionado
    const threadItems = sess.thread_id
      ? await fetchRemoteHistory({ thread_id: sess.thread_id, limit: 200 })
      : [];
    const relatedItems = await fetchRemoteHistoryRelated({
      q: window.__last_user_q || '',
      exclude_thread_id: sess.thread_id || '',
      limit: 60
    });

    // Cache = combinación para el buscador local
    _histCache = [...threadItems, ...relatedItems];

    renderHistGrouped([
      { title: 'Este chat', items: threadItems },
      { title: 'Relacionado', items: relatedItems },
    ]);
  }catch(e){
    // Fallback
    _histCache = loadHist();
    renderHist(_histCache);
  }
}

// Asegura que el botón abra el drawer con la nueva función
$btnHist.removeEventListener?.('click', openDrawer);
$btnHist.addEventListener('click', openDrawer);

// Buscador sobre el _histCache (igual que antes)
$histSearch.addEventListener('input', (e)=>{
  const term = (e.target.value||'').toLowerCase();
  const filtered = (_histCache||[]).filter(item =>
    (item.q||'').toLowerCase().includes(term) || (item.a||'').toLowerCase().includes(term)
  );
  renderHist(filtered);
});

async function fetchRemoteHistoryRelated({ q, exclude_thread_id=null, limit=50 }={}){
  const params = new URLSearchParams();
  params.set('scope', 'related');
  if (q) params.set('q', q);
  if (exclude_thread_id) params.set('exclude_thread_id', exclude_thread_id);
  if (limit) params.set('limit', String(limit));
  const r = await fetch('/history?' + params.toString());
  if(!r.ok) throw new Error('HTTP '+r.status);
  const data = await r.json();
  return normalizeRemote(data.items);
}

function renderHistGrouped(groups){
  $histList.innerHTML = '';
  groups.forEach(g=>{
    const h = document.createElement('li');
    h.className = 'hist-head';
    h.textContent = g.title;
    $histList.appendChild(h);

    if(!g.items || !g.items.length){
      const empty = document.createElement('li');
      empty.className = 'hist-empty';
      empty.textContent = 'Sin resultados';
      $histList.appendChild(empty);
      return;
    }

    g.items.slice().reverse().forEach(item=>{
      const li = document.createElement('li');
      li.className = 'hist-item';
      const meta = document.createElement('small');
      const when = new Date(item.ts || Date.now());
      meta.className = 'meta';
      meta.textContent = isNaN(when.getTime()) ? '' : when.toLocaleString();

      const q = document.createElement('p');
      q.className = 'q';
      q.textContent = item.q;

      const a = document.createElement('p');
      a.className = 'a';
      a.textContent = item.a;

      li.appendChild(meta);
      li.appendChild(q);
      li.appendChild(a);

      li.addEventListener('click', ()=>{
        $i.value = item.q;
        $i.focus();
        closeDrawer();
      });

      $histList.appendChild(li);
    });
  });
}


renderStarter();

