// Portal do Fóton. Sem dependências: fala com /api/v1 (cookie de sessão).
{
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const toast = m => { const t = $('#toast'); t.textContent = m; t.classList.add('on'); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove('on'), 1800); };
const copy = async txt => { try { await navigator.clipboard.writeText(txt); toast('Copiado'); } catch (e) { toast('Não foi possível copiar'); } };
const guardar = (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} };
const lembrar = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };

const CORES = ['#3FD0C9', '#FF8A3D', '#7AA7FF', '#F27BA8', '#9BE15D', '#B79CFF', '#FFD166'];
const CINZA = '#98A2B3';
const TT = {mapa: [null, 'Seu grafo. Sua biblioteca. Um cofre por vez.'], skills: ['Skills', 'Seu cofre no seu agente.'], docs: ['Documentação', 'Conecte seu agente ao Fóton.'], conexoes: ['Conexões', 'Os agentes que você autorizou.'], usuarios: ['Usuários', 'Quem acessa o quê.'], revisao: ['Revisão', 'Propostas dos agentes aguardando uma pessoa.'], agentes: ['Agentes', 'Cadastro, URL e governança dos agentes.']};

let eu = null, cofre = null, mapa = null;
// Permissões do cadastro da pessoa (v0.9). O servidor confere de novo em cada rota: isto só esconde o que ela não usa.
const pode = (...ps) => !!eu && (eu.papel === 'admin' || ps.some(p => (eu.permissoes || []).includes(p)));
const PERM_TELA = {mapa: ['mapa'], skills: ['documentacao'], docs: ['documentacao'], conexoes: ['conexoes'], agentes: ['agentes_ver'], revisao: ['revisao'], usuarios: ['usuarios', 'aplicativos', 'auditoria']};

/* ---------------- API ---------------- */
class NaoAutenticado extends Error {}
async function api(caminho, opcoes = {}) {
  const r = await fetch('/api/v1' + caminho, {credentials: 'same-origin', ...opcoes});
  if (r.status === 401) throw new NaoAutenticado();
  if (!r.ok) { let m = 'Erro ' + r.status; try { m = (await r.json()).erro || m; } catch (e) {} throw new Error(m); }
  return (r.headers.get('content-type') || '').includes('json') ? r.json() : r.text();
}

/* ---------------- arte das telas de entrada ---------------- */
$$('.art').forEach((el, ix) => {
  const d = document.createElement('div');
  d.innerHTML = $('#art').innerHTML.replace(/id="(\w+)"/g, `id="$1${ix}"`).replace(/url\(#(\w+)\)/g, `url(#$1${ix})`);
  el.replaceWith(d.firstElementChild);
});
$$('.shell .r svg').forEach((svg, ix) => {
  let seed = 7 + ix * 13; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  svg.querySelector('.stars').innerHTML = Array.from({length: 90}, () => `<circle cx="${(rnd()*600).toFixed(1)}" cy="${(rnd()*520).toFixed(1)}" r="${(rnd()*1.3+.2).toFixed(2)}" opacity="${(rnd()*.6+.15).toFixed(2)}"/>`).join('');
  const pts = Array.from({length: 22}, (_, i) => { const a = i/22*Math.PI*2 + rnd()*.3, r = 170 + rnd()*120; return [300 + Math.cos(a)*r, 290 + Math.sin(a)*r*.8]; });
  svg.querySelector('.net').innerHTML = pts.map((p, i) => { const q = pts[(i+1) % pts.length], c = pts[(i+5) % pts.length]; return `<line x1="${p[0]}" y1="${p[1]}" x2="${q[0]}" y2="${q[1]}"/>${i%3 ? '' : `<line x1="${p[0]}" y1="${p[1]}" x2="${c[0]}" y2="${c[1]}" stroke-opacity=".15"/>`}<circle cx="${p[0]}" cy="${p[1]}" r="${i%4 ? 2.4 : 4}" fill="#3FD0C9" stroke="none"/>`; }).join('');
  let p = '';
  for (let r = 0; r < 5; r++) { const y = 560 + r*34, h = 26 + r*3, sk = 60 + r*18, cols = 7 - r%2, w = 600/cols;
    for (let c = -1; c <= cols; c++) { const x = c*w + (r%2)*w/2, x0 = x + 6, x1 = x + w - 6;
      p += `<polygon points="${x0+sk*.15},${y} ${x1+sk*.15},${y} ${x1},${y+h} ${x0},${y+h}" fill="url(#pan${ix})" stroke="#3b4f74" stroke-width=".8"/><line x1="${(x0+x1)/2+sk*.15}" y1="${y}" x2="${(x0+x1)/2}" y2="${y+h}" stroke="#3b4f74" stroke-width=".6"/>`; } }
  svg.querySelector('.panels').innerHTML = p + '<rect y="555" width="600" height="8" fill="#FFB21A" opacity=".12"/>';
});

/* ---------------- sessão ---------------- */
$('#flogin').onsubmit = async e => {
  e.preventDefault();
  const email = $('#em').value.trim(), senha = $('#pw').value, btn = $('#entrar');
  $('#lerr').textContent = '';
  if (!email || !senha) { $('#lerr').textContent = 'Preencha e-mail e senha.'; return; }
  btn.disabled = true; btn.textContent = 'Entrando…';
  try {
    await api('/sessao', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({email, senha})});
    $('#pw').value = '';
    await carregarEu();
    location.hash = 'cofres';
  } catch (err) { $('#lerr').textContent = err instanceof NaoAutenticado ? 'E-mail ou senha incorretos.' : err.message; }
  finally { btn.disabled = false; btn.textContent = 'Entrar no Fóton'; }
};
$('#showpw').onclick = e => { const p = $('#pw'); p.type = p.type === 'password' ? 'text' : 'password'; e.target.textContent = p.type === 'password' ? 'Mostrar' : 'Ocultar'; };
$$('.sair').forEach(b => b.onclick = async () => { try { await api('/sessao', {method: 'DELETE'}); } catch (e) {} eu = null; mapa = null; location.hash = 'login'; });

async function carregarEu() {
  eu = await api('/eu');
  $('#unome').textContent = eu.nome;
  $$('[data-perm]').forEach(e => e.hidden = !pode(...e.dataset.perm.split(' ')));
  $$('.mcpurl').forEach(e => e.textContent = eu.mcp_url);
  $$('.saude').forEach(e => e.textContent = eu.mcp_url.replace(/\/mcp$/, '/saude'));
  $('#cofres').innerHTML = eu.cofres.map(c => `<button class="cofre" ${c.ativo ? '' : 'aria-disabled="true"'} data-c="${esc(c.cofre)}"><span class="ic"><svg width="20" height="20"><use href="#logo"/></svg></span><h3>${esc(c.nome)}</h3><p>${c.ativo ? `${c.setores} ${c.setores === 1 ? 'setor' : 'setores'} · ${c.documentos} ${c.documentos === 1 ? 'documento' : 'documentos'}` : 'Ainda sem setores.'}</p><span class="go">${c.ativo ? 'Explorar ' + esc(c.nome) + ' →' : 'Em breve'}</span></button>`).join('') || '<p class="muted">Sua conta ainda não tem acesso a nenhum cofre.</p>';
  $$('.cofre').forEach(b => b.onclick = () => { if (b.getAttribute('aria-disabled')) { toast('Cofre ainda não criado'); return; } escolherCofre(b.dataset.c); location.hash = 'mapa'; });
  $('#selcofre').innerHTML = eu.cofres.map(c => `<option value="${esc(c.cofre)}" ${c.ativo ? '' : 'disabled'}>${esc(c.nome)}${c.ativo ? '' : ' (em breve)'}</option>`).join('');
  const salvo = lembrar('foton.cofre');
  const ativo = eu.cofres.find(c => c.cofre === salvo && c.ativo) || eu.cofres.find(c => c.ativo);
  if (ativo && !cofre) cofre = ativo.cofre;
}
$('#selcofre').onchange = e => escolherCofre(e.target.value);
async function escolherCofre(c) {
  if (c === cofre && mapa) return;
  cofre = c; mapa = null; guardar('foton.cofre', c); $('#selcofre').value = c;
  await carregarMapa();
}

/* ---------------- roteamento ---------------- */
async function route() {
  const h = location.hash.slice(1) || 'mapa';
  const app = TT[h];
  if (h !== 'login' && !eu) {
    try { await carregarEu(); } catch (e) { location.hash = 'login'; if (!(e instanceof NaoAutenticado)) toast(e.message); return; }
  }
  $$('.view').forEach(v => v.classList.remove('on'));
  if (!app) { $('#v-' + (h === 'cofres' ? 'cofres' : 'login')).classList.add('on'); if (h === 'login') $('#em').focus(); window.scrollTo(0, 0); return; }
  if (!cofre) { location.hash = 'cofres'; return; }
  $('#v-app').classList.add('on');
  $$('.pane').forEach(p => p.classList.toggle('on', p.id === 'p-' + h));
  $$('.tabs button').forEach(b => b.setAttribute('aria-selected', b.dataset.t === h));
  $('#sttl').textContent = TT[h][1];
  titulo(h);
  if (PERM_TELA[h] && !pode(...PERM_TELA[h])) {
    const outra = Object.keys(PERM_TELA).find(t => pode(...PERM_TELA[t]));
    if (outra && outra !== h) { location.hash = outra; return; }
    toast('Sua conta não tem permissão para nenhuma área. Fale com um administrador.'); return;
  }
  if (!mapa && pode('mapa')) await carregarMapa();
  if (h === 'conexoes') carregarConexoes();
  if (h === 'usuarios') carregarAdmin();
  if (h === 'revisao') carregarRevisao();
  if (h === 'agentes') carregarAgentes();
  if (h === 'mapa') requestAnimationFrame(() => { size(); if (!fitted) { fit(); fitted = 1; } acordar(); });
  window.scrollTo(0, 0);
}
function titulo(h = (location.hash.slice(1) || 'mapa')) { $('#ttl').textContent = TT[h]?.[0] || (mapa ? mapa.nome : ''); }
addEventListener('hashchange', route);
$$('.tabs button').forEach(b => b.onclick = () => location.hash = b.dataset.t);
$$('[data-go]').forEach(b => b.onclick = () => location.hash = b.dataset.go);

/* ---------------- mapa: dados ---------------- */
let N = [], E = [], root = null, docs = [];
async function carregarMapa() {
  try { mapa = await api('/mapa?cofre=' + encodeURIComponent(cofre)); }
  catch (e) { if (e instanceof NaoAutenticado) { eu = null; location.hash = 'login'; } else toast(e.message); return; }
  N = []; E = []; let id = 0;
  const add = o => { o.i = id++; N.push(o); return o; };
  root = add({t: 'cofre', nome: mapa.nome, cor: '#FFB21A', r: 20});
  mapa.setores.forEach((s, si) => {
    const cor = s.setor ? CORES[si % CORES.length] : CINZA;
    const sn = add({t: 'setor', nome: s.nome, cor, r: 11, chave: s.setor}); E.push([root, sn]);
    s.atribuicoes.forEach(a => {
      const an = add({t: 'atr', nome: a.nome, cor, r: 6, set: sn, chave: a.atribuicao}); E.push([sn, an]);
      a.documentos.forEach(d => { const n = add({t: d.origem === 'aprendizado' ? 'apr' : 'doc', nome: d.titulo, cor, r: d.origem === 'aprendizado' ? 2 : 3, st: d.status, upd: d.atualizado_em, autor: d.autor, id: d.id, set: sn, par: an}); E.push([an, n]); });
    });
  });
  docs = N.filter(n => n.t === 'doc' || n.t === 'apr');
  $('#count').textContent = docs.length;
  $('#ucofre').textContent = 'Cofre ' + mapa.nome;
  $('#q').placeholder = 'Buscar em ' + mapa.nome + '…';
  $$('.cofrenome').forEach(e => e.textContent = mapa.nome);
  $('#vazio').classList.toggle('on', N.length === 1);
  $('#legend').innerHTML = N.filter(n => n.t === 'setor').map(s => `<li><i style="background:${s.cor}"></i>${esc(s.nome)}</li>`).join('');
  sel = null; hov = null; fitted = 0; $('#info').classList.remove('on', 'doc'); cacheDoc.clear(); layout();
  tree($('#q').value); titulo(); skills();
  if ($('#p-mapa').classList.contains('on')) { size(); fit(); fitted = 1; }
}

// Posição inicial em fatias radiais (a física parte daqui e se acomoda).
function layout() {
  const ch = p => E.filter(e => e[0] === p).map(e => e[1]);
  N.forEach(n => { n.vx = 0; n.vy = 0; n.fx = null; n.fy = null; n.deg = 0; n.viz = new Set(); });
  E.forEach(([a, b]) => { a.deg++; b.deg++; a.viz.add(b); b.viz.add(a); });
  N.forEach(n => { n.r = {cofre: 16, setor: 9, atr: 5.5, doc: 3.2, apr: 2.6}[n.t] + Math.sqrt(n.deg) * (n.t === 'cofre' ? 1.2 : .9); });
  root.x = 0; root.y = 0;
  const tops = ch(root), groups = [];
  tops.forEach(s => { const atrs = ch(s); if (!atrs.length) groups.push({s, a: null, leaves: [], w: 2}); atrs.forEach(a => groups.push({s, a, leaves: ch(a), w: Math.max(3, ch(a).length) + 1.2})); });
  const tot = groups.reduce((t, g) => t + g.w, 0) + tops.length * 1.5 || 1;
  let ang = -Math.PI / 2;
  const jit = () => (Math.random() - .5) * 6;
  tops.forEach(s => {
    ang += .75 * 2 * Math.PI / tot; const a0 = ang;
    groups.filter(g => g.s === s).forEach(g => {
      const span = g.w * 2 * Math.PI / tot, mid = ang + span / 2;
      if (g.a) { g.a.x = Math.cos(mid) * 230 + jit(); g.a.y = Math.sin(mid) * 230 + jit(); }
      g.leaves.forEach((l, m) => { const la = ang + span * (m + .5) / g.leaves.length; l.x = Math.cos(la) * 300 + jit(); l.y = Math.sin(la) * 300 + jit(); });
      ang += span;
    });
    const mid = (a0 + ang) / 2; s.x = Math.cos(mid) * 120; s.y = Math.sin(mid) * 120;
    ang += .75 * 2 * Math.PI / tot;
  });
  alpha = 1;
  for (let i = 0; i < 120; i++) tick();  // acomoda antes do primeiro quadro
  alpha = .35;
  acordar();
}

/* ---------------- física (molas + repulsão, como o grafo do Obsidian) ---------------- */
const SIM = {repulsao: 260, alcance: 420, gravidade: .018, atrito: .42, decaimento: .0228, minimo: .003,
  dist: {setor: 120, atr: 78, doc: 42, apr: 34}, mola: .55};
let alpha = 0, alvoAlpha = 0, rodando = false;
const semMovimento = matchMedia('(prefers-reduced-motion: reduce)');
function tick() {
  const n = N.length, a = alpha;
  // repulsão entre todos os pares (até algumas centenas de nós é rápido)
  for (let i = 0; i < n; i++) { const p = N[i];
    for (let j = i + 1; j < n; j++) { const q = N[j];
      let dx = q.x - p.x, dy = q.y - p.y, l2 = dx * dx + dy * dy;
      if (l2 > SIM.alcance * SIM.alcance) continue;
      if (l2 < 1) { dx = Math.random() - .5; dy = Math.random() - .5; l2 = 1; }
      const w = SIM.repulsao * a / l2, wp = w * (q.r / 4), wq = w * (p.r / 4);
      p.vx -= dx * wp; p.vy -= dy * wp; q.vx += dx * wq; q.vy += dy * wq; } }
  // molas nas ligações
  E.forEach(([s, t]) => {
    const dx = t.x + t.vx - s.x - s.vx || .01, dy = t.y + t.vy - s.y - s.vy || .01, l = Math.hypot(dx, dy);
    const k = (l - SIM.dist[t.t]) / l * a * SIM.mola / Math.min(s.deg, t.deg), b = s.deg / (s.deg + t.deg);
    t.vx -= dx * k * b; t.vy -= dy * k * b; s.vx += dx * k * (1 - b); s.vy += dy * k * (1 - b); });
  // gravidade fraca para o centro e integração
  N.forEach(p => { p.vx -= p.x * SIM.gravidade * a; p.vy -= p.y * SIM.gravidade * a;
    if (p.fx != null) { p.x = p.fx; p.y = p.fy; p.vx = p.vy = 0; return; }
    p.vx *= 1 - SIM.atrito; p.vy *= 1 - SIM.atrito; p.x += p.vx; p.y += p.vy; });
  alpha += (alvoAlpha - alpha) * SIM.decaimento;
}
function acordar(alvo) {
  if (alvo != null) alvoAlpha = alvo;
  if (alpha < .1 && alvo) alpha = .1 + alvo;
  if (rodando) return; rodando = true; requestAnimationFrame(quadro);
}
function quadro() {
  if (semMovimento.matches) { while (alpha > SIM.minimo && !arrasto) tick(); }
  else if (alpha > SIM.minimo || arrasto) tick();
  animarCamera(); draw();
  const anima = (alpha > SIM.minimo || arrasto || camAlvo || Math.abs(fade - fadeAlvo) > .01) && cv.offsetParent;
  if (anima) requestAnimationFrame(quadro); else rodando = false;
}

/* ---------------- biblioteca ---------------- */
let hl = null;
function tree(f) {
  f = (f || '').toLowerCase();
  const m = n => !f || n.nome.toLowerCase().includes(f);
  const li = (n, cls, kids = '') => `<li class="${cls}"><button data-n="${n.i}" title="${esc(n.nome)}"><i style="background:${n.t === 'apr' ? 'transparent;border:1.5px solid ' + n.cor : n.cor}"></i><span>${esc(n.nome)}</span></button>${kids}</li>`;
  const ch = p => E.filter(e => e[0] === p).map(e => e[1]);
  const sub = (p, lv) => { const out = ch(p).map(k => { const inner = sub(k, lv + 1); return (m(k) || inner) ? li(k, 'lv' + lv, inner) : ''; }).join(''); return out ? `<ul>${out}</ul>` : ''; };
  $('#tree').innerHTML = root ? `<ul>${li(root, 'lv0', sub(root, 1))}</ul>` : '';
  $$('#tree button').forEach(b => b.onclick = () => { const n = N[+b.dataset.n]; if (location.hash !== '#mapa') location.hash = 'mapa'; setTimeout(() => select(n, true), 60); });
  hl = f ? new Set(N.filter(m).map(n => n.i)) : null; draw();
}
$('#q').oninput = e => tree(e.target.value);
addEventListener('keydown', e => { if (e.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) && $('#v-app').classList.contains('on')) { e.preventDefault(); $('#q').focus(); } });

/* ---------------- mapa: câmera e desenho ---------------- */
const cv = $('#cv'), cx = cv.getContext('2d');
let W = 0, H = 0, dpr = 1, cam = {x: 0, y: 0, k: 1}, camAlvo = null, sel = null, hov = null, fitted = 0, fade = 0, fadeAlvo = 0, foco = null;
function size() { const r = cv.getBoundingClientRect(); dpr = devicePixelRatio || 1; W = r.width; H = r.height; cv.width = W * dpr; cv.height = H * dpr; }
const ro = new ResizeObserver(() => { if (cv.offsetParent) { size(); draw(); } }); ro.observe(cv);
function limites() { let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity; N.forEach(n => { a = Math.min(a, n.x); b = Math.min(b, n.y); c = Math.max(c, n.x); d = Math.max(d, n.y); }); return [a, b, c, d]; }
function fit(animado) {
  if (!N.length || !W) return;
  const [a, b, c, d] = limites(), k = Math.max(.25, Math.min(1.8, Math.min(W / (c - a + 140), H / (d - b + 170))));
  const alvo = {x: -(a + c) / 2, y: -(b + d) / 2 + 14 / k, k};
  if (animado) moverCamera(alvo); else { Object.assign(cam, alvo); draw(); }
}
function moverCamera(alvo) { if (semMovimento.matches) { Object.assign(cam, alvo); draw(); return; } camAlvo = alvo; acordar(); }
function animarCamera() {
  if (!camAlvo) return;
  const t = .16; cam.x += (camAlvo.x - cam.x) * t; cam.y += (camAlvo.y - cam.y) * t; cam.k += (camAlvo.k - cam.k) * t;
  if (Math.abs(camAlvo.k - cam.k) < .002 && Math.hypot(camAlvo.x - cam.x, camAlvo.y - cam.y) < .5) { Object.assign(cam, camAlvo); camAlvo = null; }
}
const toS = (x, y) => [(x + cam.x) * cam.k + W / 2, (y + cam.y) * cam.k + H / 2];
const toW = (x, y) => [(x - W / 2) / cam.k - cam.x, (y - H / 2) / cam.k - cam.y];
const raio = n => n.r * Math.min(2.2, Math.max(.7, Math.sqrt(cam.k))) * (n === foco ? 1 + .35 * fade : 1);
function draw() {
  if (!W) return; cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.clearRect(0, 0, W, H);
  // foco = nó sob o mouse (ou selecionado); o resto esmaece suavemente
  foco = hov || sel; fadeAlvo = foco ? 1 : 0; fade += (fadeAlvo - fade) * .18;
  const viz = foco ? foco.viz : null;
  const apagado = n => (hl && !hl.has(n.i)) ? .12 : (foco && n !== foco && !viz.has(n)) ? 1 - .82 * fade : 1;
  E.forEach(([a, b]) => {
    const [x1, y1] = toS(a.x, a.y), [x2, y2] = toS(b.x, b.y), ligada = foco && (a === foco || b === foco);
    cx.globalAlpha = ligada ? 1 : Math.min(apagado(a), apagado(b)) * (b.t === 'setor' ? .55 : .3);
    cx.strokeStyle = ligada ? b.cor : '#C7CEDA'; cx.lineWidth = ligada ? 1.8 : b.t === 'setor' ? 1.3 : .9;
    cx.beginPath(); cx.moveTo(x1, y1); cx.lineTo(x2, y2); cx.stroke(); });
  N.forEach(n => {
    const [x, y] = toS(n.x, n.y), r = raio(n); cx.globalAlpha = apagado(n);
    if (n.t === 'cofre' || n === foco) { cx.fillStyle = n.cor + '33'; cx.beginPath(); cx.arc(x, y, r * 1.9, 0, 7); cx.fill(); }
    cx.fillStyle = n.cor; cx.strokeStyle = n.cor; cx.lineWidth = 1.4; cx.beginPath(); cx.arc(x, y, r, 0, 7); n.t === 'apr' ? cx.stroke() : cx.fill();
    if (n === sel) { cx.strokeStyle = '#F7F4EC'; cx.lineWidth = 2; cx.beginPath(); cx.arc(x, y, r + 3.5, 0, 7); cx.stroke(); }
  });
  // rótulos: aparecem com o zoom (como no Obsidian) e sempre no foco e vizinhos
  cx.textAlign = 'center'; cx.shadowColor = '#0E1117'; cx.shadowBlur = 4;
  N.forEach(n => {
    const limiar = {cofre: 0, setor: .25, atr: .55, doc: 1.05, apr: 1.3}[n.t];
    let op = Math.max(0, Math.min(1, (cam.k - limiar) / .3));
    if (foco && (n === foco || viz.has(n))) op = Math.max(op, fade);
    op *= apagado(n); if (op < .03) return;
    const [x, y] = toS(n.x, n.y), r = raio(n);
    cx.globalAlpha = op; cx.font = `${n.t === 'cofre' ? '600 14px' : n.t === 'setor' ? '600 13px' : n === foco ? '600 12.5px' : '500 11.5px'} Inter,sans-serif`;
    cx.fillStyle = n.t === 'doc' || n.t === 'apr' ? '#C7CEDA' : '#F7F4EC';
    cx.fillText(n.nome.length > 42 && n !== foco ? n.nome.slice(0, 40) + '…' : n.nome, x, y + r + 14);
  });
  cx.shadowBlur = 0; cx.globalAlpha = 1;
  $('#zl').textContent = Math.round(cam.k * 100) + '%';
  posicionarPrevia();
}
function pick(px, py) { let best = null, bd = 1e9; N.forEach(n => { const [x, y] = toS(n.x, n.y); const d = Math.hypot(x - px, y - py), r = Math.max(8, raio(n) + 4); if (d < r && d < bd) { bd = d; best = n; } }); return best; }

/* ---------------- interação: arrastar nó, mover o mapa, zoom e pinça ---------------- */
let arrasto = null, moved = 0; const dedos = new Map();
const local = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
cv.addEventListener('pointerdown', e => {
  cv.setPointerCapture(e.pointerId); dedos.set(e.pointerId, local(e)); moved = 0; esconderPrevia();
  if (dedos.size === 2) { arrasto = {pinca: [...dedos.values()], k: cam.k}; return; }
  const [px, py] = local(e), n = pick(px, py);
  if (n) { arrasto = {no: n}; n.fx = n.x; n.fy = n.y; acordar(.3); }
  else arrasto = {x: e.clientX, y: e.clientY, cx: cam.x, cy: cam.y};
  cv.classList.add('drag');
});
cv.addEventListener('pointermove', e => {
  const [px, py] = local(e);
  if (dedos.has(e.pointerId)) dedos.set(e.pointerId, [px, py]);
  if (arrasto?.pinca && dedos.size === 2) {
    const [a, b] = [...dedos.values()], [a0, b0] = arrasto.pinca;
    const f = Math.hypot(a[0] - b[0], a[1] - b[1]) / Math.hypot(a0[0] - b0[0], a0[1] - b0[1]);
    zoomAt(arrasto.k * f / cam.k, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2); moved = 1; return;
  }
  if (arrasto?.no) { const [wx, wy] = toW(px, py); arrasto.no.fx = wx; arrasto.no.fy = wy; moved = 1; acordar(.3); return; }
  if (arrasto) { const dx = e.clientX - arrasto.x, dy = e.clientY - arrasto.y; if (Math.abs(dx) + Math.abs(dy) > 3) moved = 1; camAlvo = null; cam.x = arrasto.cx + dx / cam.k; cam.y = arrasto.cy + dy / cam.k; draw(); return; }
  const h = pick(px, py);
  if (h !== hov) { hov = h; cv.style.cursor = h ? 'pointer' : 'grab'; agendarPrevia(h); acordar(); }
});
function soltar(e) {
  dedos.delete(e.pointerId); cv.classList.remove('drag');
  if (!arrasto) return;
  if (arrasto.no) { const n = arrasto.no; n.fx = n.fy = null; alvoAlpha = 0; if (!moved) select(n, true); }
  else if (!arrasto.pinca && !moved) select(null);
  arrasto = dedos.size ? arrasto : null;
}
cv.addEventListener('pointerup', soltar); cv.addEventListener('pointercancel', soltar);
cv.addEventListener('pointerleave', () => { if (!arrasto && hov) { hov = null; esconderPrevia(); acordar(); } });
function zoomAt(f, px = W / 2, py = H / 2) { camAlvo = null; const [wx, wy] = toW(px, py); cam.k = Math.max(.15, Math.min(5, cam.k * f)); const [nx, ny] = toW(px, py); cam.x += nx - wx; cam.y += ny - wy; draw(); }
cv.addEventListener('wheel', e => { e.preventDefault(); const [px, py] = local(e); zoomAt(Math.exp(-e.deltaY * .0015), px, py); }, {passive: false});
$('#zi').onclick = () => moverCamera({...cam, k: Math.min(5, cam.k * 1.35)});
$('#zo').onclick = () => moverCamera({...cam, k: Math.max(.15, cam.k / 1.35)});
$('#fit').onclick = () => { select(null); alpha = Math.max(alpha, .25); acordar(); fit(true); };

/* ---------------- prévia ao passar o mouse e painel ao clicar ---------------- */
const cacheDoc = new Map();
async function pegarDoc(id) { if (!cacheDoc.has(id)) cacheDoc.set(id, api('/documentos/' + id).catch(e => { cacheDoc.delete(id); throw e; })); return cacheDoc.get(id); }
let previaNo = null, previaT = null;
const pv = $('#pv');
function agendarPrevia(n) {
  clearTimeout(previaT); esconderPrevia();
  if (!n || !n.id || n === sel) return;
  previaT = setTimeout(async () => {
    previaNo = n; pv.innerHTML = `<b>${esc(n.nome)}</b><p class="note">Carregando…</p>`; pv.classList.add('on'); posicionarPrevia();
    try { const d = await pegarDoc(n.id); if (previaNo !== n) return;
      pv.innerHTML = `<b>${esc(d.titulo)}</b><span class="note">${esc(d.setor_nome)} · ${esc(d.atribuicao_nome)} · ${esc(d.status)}</span>${md(resumo(d.conteudo, 700))}`; posicionarPrevia();
    } catch (e) { if (previaNo === n) pv.innerHTML = `<b>${esc(n.nome)}</b><p class="erro">${esc(e.message)}</p>`; }
  }, 380);
}
function esconderPrevia() { previaNo = null; pv.classList.remove('on'); }
function posicionarPrevia() {
  if (!previaNo || !pv.classList.contains('on')) return;
  const [x, y] = toS(previaNo.x, previaNo.y), w = pv.offsetWidth, h = pv.offsetHeight, r = raio(previaNo);
  let left = x + r + 14, top = y - h / 2;
  if (left + w > W - 8) left = x - r - 14 - w;
  pv.style.left = Math.max(8, left) + 'px'; pv.style.top = Math.max(8, Math.min(H - h - 8, top)) + 'px';
}
function resumo(texto, max) {
  const corpo = texto.replace(/^---\n[\s\S]*?\n---\n?/, '').replace(/<!--[\s\S]*?-->/g, '');
  if (corpo.length <= max) return corpo;
  const corte = corpo.lastIndexOf('\n', max); return corpo.slice(0, corte > max / 2 ? corte : max) + '\n\n…';
}

const TL = {cofre: 'Cofre', setor: 'Setor', atr: 'Atribuição', doc: 'Rotina', apr: 'Aprendizado de agente'};
const DESC = {cofre: 'Nó principal do cofre. Liga todos os setores.', setor: 'Setor do cofre. Equivale a uma squad no modelo.', atr: 'Responsabilidade do setor. Agrupa as rotinas.', doc: 'Documento de rotina escrito pela equipe.', apr: 'Gravado por um agente com gravar_aprendizado. Aguarda revisão de uma pessoa do setor.'};
function select(n, centralizar) {
  sel = n; esconderPrevia(); $$('#tree button').forEach(b => b.classList.toggle('sel', !!n && +b.dataset.n === n.i));
  const box = $('#info'); if (!n) { box.classList.remove('on', 'doc'); acordar(); return; }
  box.classList.add('on'); box.classList.toggle('doc', !!n.id); box.scrollTop = 0;
  $('#itp').textContent = TL[n.t]; $('#itp').style.color = n.cor; $('#ih').textContent = n.nome; $('#ip').textContent = DESC[n.t];
  const kids = [...n.viz].filter(k => k !== n.par && k !== n.set && k !== root), rows = [];
  if (n.t === 'cofre') rows.push(['Setores', kids.length], ['Documentos', docs.length]);
  if (n.t === 'setor') rows.push(['Atribuições', kids.length], ['Documentos', docs.filter(d => d.set === n).length]);
  if (n.t === 'atr') rows.push(['Setor', n.set.nome], ['Rotinas', kids.filter(k => k.t === 'doc').length], ['Pendentes', kids.filter(k => k.t === 'apr').length]);
  if (n.id) { rows.push(['Setor', n.set.nome], ['Atribuição', n.par.nome], ['Status', n.st], ['Atualizado', n.upd]); if (n.autor) rows.push(['Autor', n.autor]); }
  $('#idl').innerHTML = rows.map(([a, b]) => `<dt>${a}</dt><dd>${esc(b)}</dd>`).join('');
  // ligações clicáveis, como os backlinks do Obsidian
  const ligados = [...n.viz].sort((a, b) => a.t.localeCompare(b.t) || a.nome.localeCompare(b.nome));
  $('#ilig').innerHTML = ligados.length ? `<span class="note">Ligações</span>${ligados.map(k => `<button data-n="${k.i}"><i style="background:${k.cor}"></i>${esc(k.nome)}</button>`).join('')}` : '';
  $$('#ilig button').forEach(b => b.onclick = () => select(N[+b.dataset.n], true));
  $('#ia').innerHTML = n.id ? '<button class="btn sm" id="iopen">Abrir em tela cheia</button>' : '';
  $('#iconteudo').innerHTML = '';
  if (n.id) {
    $('#iopen').onclick = () => abrirDoc(n.id);
    $('#iconteudo').innerHTML = '<p class="note">Carregando conteúdo…</p>';
    pegarDoc(n.id).then(d => { if (sel === n) $('#iconteudo').innerHTML = md(d.conteudo); })
      .catch(e => { if (sel === n) $('#iconteudo').innerHTML = `<p class="erro">${esc(e.message)}</p>`; });
  }
  if (centralizar !== false) {
    // amplia em direção ao nó; documentos ficam mais perto, como abrir uma nota no grafo
    const k = Math.max(cam.k, {cofre: .7, setor: 1, atr: 1.35, doc: 1.9, apr: 1.9}[n.t]);
    // com o painel aberto à direita, o nó fica no centro da área livre à esquerda
    const desloc = W > 900 && box.offsetWidth ? -(box.offsetWidth / 2 + 16) / k : 0;
    moverCamera({x: -n.x + desloc, y: -n.y, k});
  }
  acordar();
}
$('#info .x').onclick = () => select(null);
addEventListener('keydown', e => { if (e.key === 'Escape' && sel && !dlg.open && $('#p-mapa').classList.contains('on')) select(null); });

/* ---------------- diálogo, documento e busca ---------------- */
const dlg = $('#dlg');
function modal(t, html, copyTxt) { $('#dh').textContent = t; $('#db').innerHTML = html; const c = $('#dcopy'); c.hidden = !copyTxt; c.onclick = () => copy(copyTxt); if (!dlg.open) dlg.showModal(); }
$('#dx').onclick = () => dlg.close();
dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });

// Markdown simples e seguro: tudo é escapado antes de virar HTML.
function md(texto) {
  let corpo = texto, cab = '';
  const m = texto.match(/^---\n([\s\S]*?)\n---\n?/);
  if (m) { cab = m[1]; corpo = texto.slice(m[0].length); }
  const inl = s => esc(s).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>');
  const out = []; let lista = null, bloco = null, tab = [];
  const fechar = () => { if (lista) { out.push(`</${lista}>`); lista = null; } if (tab.length) { out.push('<div class="scroll"><table>' + tab.map((r, i) => `<tr>${r.map(c => i ? `<td>${inl(c)}</td>` : `<th>${inl(c)}</th>`).join('')}</tr>`).join('') + '</table></div>'); tab = []; } };
  for (const l of corpo.split('\n')) {
    if (l.startsWith('```')) { if (bloco !== null) { out.push(`<pre>${esc(bloco)}</pre>`); bloco = null; } else { fechar(); bloco = ''; } continue; }
    if (bloco !== null) { bloco += l + '\n'; continue; }
    if (/^\s*<!--.*-->\s*$/.test(l)) continue;
    const h = l.match(/^(#{1,3})\s+(.*)/);
    if (h) { fechar(); out.push(`<h${h[1].length}>${inl(h[2])}</h${h[1].length}>`); continue; }
    if (/^\s*\|/.test(l)) { if (lista) { out.push(`</${lista}>`); lista = null; } if (!/^\s*\|[\s\-:|]+\|\s*$/.test(l)) tab.push(l.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim())); continue; }
    const li = l.match(/^\s*([-*]|\d+\.)\s+(.*)/);
    if (li) { const tipo = /\d/.test(li[1]) ? 'ol' : 'ul'; if (tab.length) fechar(); if (lista !== tipo) { if (lista) out.push(`</${lista}>`); out.push(`<${tipo}>`); lista = tipo; } out.push(`<li>${inl(li[2])}</li>`); continue; }
    fechar(); if (l.trim()) out.push(`<p>${inl(l)}</p>`);
  }
  if (bloco !== null) out.push(`<pre>${esc(bloco)}</pre>`);
  fechar();
  return (cab ? `<details class="card" style="margin-bottom:12px"><summary>Cabeçalho da rotina</summary><pre>${esc(cab)}</pre></details>` : '') + `<div class="md">${out.join('')}</div>`;
}
async function abrirDoc(id) {
  modal('Carregando…', '<p class="muted">Carregando documento…</p>');
  try {
    const d = await api('/documentos/' + id);
    const meta = `<div class="row" style="margin-bottom:12px"><span class="tag">${esc(d.setor_nome)}</span><span class="tag">${esc(d.atribuicao_nome)}</span><span class="tag ${d.status === 'pendente' ? 'am' : 'si'}">${esc(d.status)}</span><span class="note">#${d.id} · atualizado ${esc(d.atualizado_em.slice(0, 10))}${d.autor ? ' · por ' + esc(d.autor) : ''}</span></div>`;
    modal(d.titulo, meta + md(d.conteudo), d.conteudo);
  } catch (e) { modal('Documento', `<p class="erro">${esc(e.message)}</p>`); }
}
$('#bbase').onclick = () => {
  modal('Buscar na base', `<div class="inp" style="margin-bottom:12px"><input id="bq" type="search" placeholder="Pergunte como a um colega: como pago um boleto vencido?"></div><p class="note" style="margin-bottom:10px">A mesma busca que os agentes usam: por significado e por palavras, só no cofre ${esc(mapa ? mapa.nome : '')}.</p><div class="res" id="br"></div>`);
  $('#bq').value = $('#q').value;
  let t = null, seq = 0;
  const run = async () => {
    const q = $('#bq').value.trim(), meu = ++seq;
    if (!q) { $('#br').innerHTML = ''; return; }
    $('#br').innerHTML = '<p class="muted">Buscando…</p>';
    try {
      const r = await api(`/busca?cofre=${encodeURIComponent(cofre)}&q=${encodeURIComponent(q)}`);
      if (meu !== seq) return;
      $('#br').innerHTML = r.length ? r.map(x => `<button data-id="${x.documento_id}"><b>${esc(x.titulo)}</b><span>${esc(x.setor)} · ${esc(x.atribuicao)} · ${esc(x.secao || 'início')} · ${esc(x.status)}</span><p>${esc(x.texto.slice(0, 220))}${x.texto.length > 220 ? '…' : ''}</p></button>`).join('') : '<p class="muted">Nada encontrado neste cofre.</p>';
      $$('#br button').forEach(b => b.onclick = () => abrirDoc(+b.dataset.id));
    } catch (e) { if (meu === seq) $('#br').innerHTML = `<p class="erro">${esc(e.message)}</p>`; }
  };
  $('#bq').oninput = () => { clearTimeout(t); t = setTimeout(run, 300); };
  run(); $('#bq').focus();
};

/* ---------------- skills ---------------- */
let skillTexto = '';
async function pegarSkill() { if (!skillTexto) skillTexto = await api('/skill?cofre=' + encodeURIComponent(cofre)); return skillTexto; }
$('#vskill').onclick = async () => { try { const s = await pegarSkill(); modal(`SKILL.md · foton-${cofre}`, `<pre>${esc(s)}</pre>`, s); } catch (e) { toast(e.message); } };
$('#cskill').onclick = async () => { try { copy(await pegarSkill()); } catch (e) { toast(e.message); } };
function skills() {
  skillTexto = '';
  $('#sktag').textContent = `Skill v0.1 · Cofre ${mapa.nome}`;
  $('#skh').textContent = `Skill inicial do ${mapa.nome}`;
  const atrs = N.filter(n => n.t === 'atr');
  $('#skgrid').innerHTML = atrs.map(a => { const n = E.filter(e => e[0] === a && e[1].t === 'doc').length; return `<div class="card sk"><span class="tag" style="color:${a.cor};align-self:flex-start">${esc(a.set.nome)}</span><h3>${esc(a.nome)}</h3><p>${n} ${n === 1 ? 'rotina documentada' : 'rotinas documentadas'}</p><div class="row"><span class="tag">Sem skill própria</span></div></div>`; }).join('') || '<p class="muted">Nenhuma atribuição neste cofre ainda.</p>';
}
$('#steps').innerHTML = [['Pegue a skill do cofre', 'Copie o SKILL.md, gerado com os setores atuais do cofre.'], ['Entregue a skill ao agente', 'Cole o conteúdo na conversa ou instale como skill no cliente.'], ['Conecte o MCP', 'Adicione a URL do servidor no cliente e autorize no navegador com sua conta.'], ['Confirme o acesso', 'Peça ao agente para chamar estrutura_conhecimento antes de consultar.']].map(([h, p], i) => `<div class="card step"><span class="n">0${i + 1}</span><div><h3>${h}</h3><p>${p}</p></div></div>`).join('');
const PR = {
  nova: ['Rotina nova', 'Organize uma rotina que ainda não está na base, seção por seção.', (a, o) => `Use a skill foton-${cofre}. Quero documentar uma rotina nova${a ? ` da atribuição "${a}"` : ''}${o ? ` com o objetivo de ${o}` : ''}.\n1. Busque no Fóton se já existe algo parecido e me mostre.\n2. Me entreviste seção por seção do modelo de rotina (12 seções), uma pergunta por vez.\n3. Monte o Markdown com o cabeçalho YAML preenchido e status "rascunho".\n4. Não grave nada no Fóton sem eu confirmar.`],
  exist: ['Rotina existente', 'Entenda a rotina atual, preserve as regras e planeje a próxima mudança.', (a, o) => `Use a skill foton-${cofre}. Quero revisar uma rotina existente${a ? ` da atribuição "${a}"` : ''}${o ? ` para ${o}` : ''}.\n1. Busque a rotina no Fóton e leia o documento inteiro.\n2. Resuma o passo a passo, as regras SEMPRE/NUNCA e as exceções, citando o documento_id.\n3. Aponte lacunas e aprendizados pendentes ligados a ela.\n4. Proponha as mudanças como aprendizado pendente, só depois do meu ok.`]
};
function prompts() {
  const a = $('#pa').value.trim(), o = $('#po').value.trim(), abertos = $$('.pc.open').map(p => p.dataset.k);
  $('#pcs').innerHTML = Object.entries(PR).map(([k, [h, d, f]]) => `<div class="card pc ${abertos.includes(k) ? 'open' : ''}" data-k="${k}"><div><h3>${h}</h3><p class="note">${d}</p></div><div class="row"><button class="btn pri sm" data-cp="${k}"><svg class="ico"><use href="#i-copy"/></svg>Copiar prompt</button><button class="btn sm" data-tg="${k}">Ver texto</button></div><pre>${esc(f(a, o))}</pre></div>`).join('');
  $$('[data-cp]').forEach(b => b.onclick = () => copy(PR[b.dataset.cp][2]($('#pa').value.trim(), $('#po').value.trim())));
  $$('[data-tg]').forEach(b => b.onclick = () => b.closest('.pc').classList.toggle('open'));
}
$('#pa').oninput = $('#po').oninput = prompts; prompts();
$('#cli').innerHTML = [['Claude.ai, Desktop e Cowork', 'Conector personalizado com a URL do MCP', 'A testar'], ['Claude Code', 'claude mcp add --transport http com a URL do MCP', 'A testar'], ['Grok Bot / OpenBot', 'Servidor MCP remoto com OAuth', 'Alvo da proposta'], ['Cursor, Codex e outros', 'Cliente MCP HTTP com OAuth', 'Sem roteiro ainda']].map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('');

/* ---------------- docs ---------------- */
$('#dsteps').innerHTML = [['Adicione o Fóton no cliente', 'Use a URL do MCP. O cliente descobre sozinho como pedir acesso.'], ['Autorize no navegador', 'Entre com seu e-mail e senha do Fóton e confira as permissões antes de permitir.'], ['Confira o contexto', 'Comece com estrutura_conhecimento e consulte só o seu cofre.']].map(([h, p], i) => `<div class="card step"><span class="n">0${i + 1}</span><div><h3>${h}</h3><p>${p}</p></div></div>`).join('');
$('#asteps').innerHTML = [['Aplicativo liberado', 'O administrador cadastra o aplicativo (client_id e URI de retorno) em Usuários e acessos.'], ['Consentimento', 'O cliente abre o navegador com PKCE; você entra e autoriza. A senha fica só no Fóton.'], ['Uso e revogação', 'O servidor sabe quem é a pessoa por trás do agente, limita os cofres e registra quem propôs cada aprendizado. Revogue em Minhas conexões.']].map(([h, p], i) => `<div class="card step"><span class="n">0${i + 1}</span><div><h3>${h}</h3><p>${p}</p></div></div>`).join('');
$('#tools').innerHTML = [['estrutura_conhecimento', 'Mostra cofres, setores e atribuições a que o agente tem acesso, com a contagem de documentos.', '(sem argumentos)', 'leitura'], ['buscar_conhecimento', 'Busca híbrida (palavras + significado) nos trechos das rotinas.', 'pergunta, cofre?, setor?, atribuicao?, limite?, incluir_pendentes?', 'leitura'], ['ler_documento', 'Devolve o documento inteiro a partir do documento_id da busca.', 'documento_id', 'leitura'], ['listar_documentos', 'Lista os documentos, por cofre, setor, atribuição e origem.', 'cofre?, setor?, atribuicao?, origem?', 'leitura'], ['gravar_aprendizado', 'Registra exceção, correção ou atalho. Entra como pendente até revisão humana.', 'titulo, conteudo, setor, atribuicao?, cofre?, tags?, fonte?', 'escrita']].map(([n, d, a, k]) => `<div class="card tool"><h3>${n}</h3><p>${d}</p><code>${a}</code><span class="tag ${k === 'escrita' ? 'am' : 'si'}" style="width:max-content">${k}</span></div>`).join('');
$('#campos').innerHTML = [['id', 'Identificador único, ex.: financeiro-contas-a-pagar-diario'], ['cofre', 'Cofre (padrão: administrativo)'], ['setor', 'Setor do cofre (nó do grafo)'], ['atribuicao', 'Atribuição dentro do setor (nó do grafo)'], ['responsavel / substituto', 'Quem executa e quem cobre'], ['frequencia / quando', 'Gatilho da rotina'], ['sistemas', 'ERP, bancos, e-mail'], ['autonomia_do_bot', 'consultar, sugerir ou executar_com_aprovacao'], ['status', 'rascunho, revisado ou validado']].map(r => `<tr><td><code>${r[0]}</code></td><td>${r[1]}</td></tr>`).join('');

/* ---------------- abas internas e utilidades ---------------- */
$$('.sub').forEach(g => g.querySelectorAll('button').forEach(b => b.onclick = () => { g.querySelectorAll('button').forEach(x => x.setAttribute('aria-selected', x === b)); $$(`.dpane[data-g=${g.dataset.g}]`).forEach(p => p.classList.toggle('on', p.dataset.s === b.dataset.s)); }));
$$('[data-copy]').forEach(b => b.onclick = () => copy($(b.dataset.copy).textContent));
$('#sobre').onclick = () => modal('Sobre o Fóton', '<p style="margin-bottom:10px">Fóton é a base de conhecimento dos agentes da SmartSun: rotinas documentadas pela equipe, servidas aos agentes por MCP, com aprendizados revisados por pessoas.</p><p class="muted">Hierarquia: cofre › setor › atribuição › rotina.</p>');


/* ---------------- menu de configurações ---------------- */
const cfg = $('#cfg'), cfgmenu = $('#cfgmenu');
cfg.onclick = e => { e.stopPropagation(); cfgmenu.hidden = !cfgmenu.hidden; cfg.setAttribute('aria-expanded', !cfgmenu.hidden); };
addEventListener('click', () => { cfgmenu.hidden = true; cfg.setAttribute('aria-expanded', 'false'); });
addEventListener('keydown', e => { if (e.key === 'Escape') cfgmenu.hidden = true; });

const quando = iso => { if (!iso) return '—'; const d = new Date(iso); return isNaN(d) ? esc(iso) : d.toLocaleString('pt-BR', {dateStyle: 'short', timeStyle: 'short'}); };
const dia = iso => { if (!iso) return '—'; const d = new Date(iso); return isNaN(d) ? esc(iso) : d.toLocaleDateString('pt-BR'); };
const ativa = c => c.ativo && !(c.expira_em && new Date(c.expira_em) < new Date());
function situacao(c) {
  if (!c.ativo) return '<span class="st-off">Revogada</span>';
  if (c.expira_em && new Date(c.expira_em) < new Date()) return '<span class="st-venc">Vencida</span>';
  return '<span class="st-ok">Ativa</span>';
}
const ESCOPOS = {'conhecimento:ler': 'Ler', 'conhecimento:propor': 'Propor aprendizados'};
const escopos = c => (Array.isArray(c.escopos) ? c.escopos : String(c.escopos || '').split(/\s+/)).filter(Boolean).map(s => `<span class="tag">${esc(ESCOPOS[s] || s)}</span>`).join(' ');
// confirmação dentro da página (o portal não usa confirm() do navegador)
function confirmar(titulo, texto, rotulo = 'Confirmar') {
  return new Promise(res => {
    modal(titulo, `<p style="margin-bottom:16px">${texto}</p><div class="row"><button class="btn pri" id="cfsim">${esc(rotulo)}</button><button class="btn" id="cfnao">Cancelar</button></div>`);
    const fim = v => { dlg.close(); res(v); };
    $('#cfsim').onclick = () => fim(true); $('#cfnao').onclick = () => fim(false);
    dlg.addEventListener('close', () => res(false), {once: true});
  });
}
/* ---------------- minhas conexões ---------------- */
async function carregarConexoes() {
  $('#curl').textContent = eu.mcp_url;
  try {
    const cs = await api('/conexoes');
    $('#clista').innerHTML = cs.length ? cs.map(c => `<tr><td><b>${esc(c.cliente_nome || c.client_id)}</b></td><td>${escopos(c)}</td><td>${dia(c.criado_em)}</td><td>${quando(c.ultimo_uso)}</td><td>${situacao(c)}</td><td>${ativa(c) ? `<button class="btn sm" data-rev="${esc(c.id)}">Revogar</button>` : ''}</td></tr>`).join('') : '<tr><td colspan="6" class="muted">Nenhum agente conectado ainda.</td></tr>';
    $$('#clista [data-rev]').forEach(b => b.onclick = async () => {
      if (!await confirmar('Revogar conexão', 'O agente perde o acesso na hora. Para voltar, ele precisa pedir autorização de novo.', 'Revogar')) return;
      try { await api('/conexoes/' + encodeURIComponent(b.dataset.rev), {method: 'DELETE'}); toast('Conexão revogada'); carregarConexoes(); } catch (e) { toast(e.message); }
    });
  } catch (e) { $('#clista').innerHTML = `<tr><td colspan="6" class="erro">${esc(e.message)}</td></tr>`; }
}

/* ---------------- administração de usuários ---------------- */
let estrutura = null, usuarios = [], clientes = [];
function nomeAcesso(a) {
  const c = estrutura?.find(x => x.cofre === a.cofre), s = c?.setores.find(x => x.setor === a.setor), t = s?.atribuicoes.find(x => x.atribuicao === a.atribuicao);
  return [c?.nome || a.cofre, a.setor && (s?.nome || a.setor), a.atribuicao && (t?.nome || a.atribuicao)].filter(Boolean).join(' › ');
}
const chipsAcesso = u => u.acesso == null ? '<span class="tag am">Todos os cofres</span>' : u.acesso.length ? `<div class="chips">${u.acesso.map(a => `<span class="tag">${esc(nomeAcesso(a))}</span>`).join('')}</div>` : '<span class="muted">Nenhum</span>';
async function carregarAdmin() {
  try {
    if (pode('usuarios')) await carregarUsuarios();
    if (pode('aplicativos')) await carregarAplicativos();
  } catch (e) { $('#ulista').innerHTML = `<tr><td colspan="7" class="erro">${esc(e.message)}</td></tr>`; }
}
let permCat = null;
const chipsPerm = u => u.papel === 'admin' ? '<span class="tag am">Todas</span>' : `<div class="chips">${(u.permissoes_efetivas || []).map(p => `<span class="tag">${esc(permCat?.find(c => c.chave === p)?.nome || p)}</span>`).join('') || '<span class="muted">Nenhuma</span>'}</div>`;
async function carregarUsuarios() {
    [estrutura, usuarios, permCat] = await Promise.all([estrutura || api('/admin/estrutura'), api('/admin/usuarios'), permCat || api('/admin/permissoes')]);
    $('#ulista').innerHTML = usuarios.map(u => `<tr><td><b>${esc(u.nome)}</b><br><span class="note">${esc(u.email)}</span></td><td>${u.papel === 'admin' ? '<span class="tag am">Administrador</span>' : '<span class="tag">Membro</span>'}</td><td>${chipsAcesso(u)}</td><td>${chipsPerm(u)}</td><td>${u.conexoes_ativas ?? 0}</td><td>${u.ativo ? '<span class="st-ok">Ativo</span>' : '<span class="st-off">Desativado</span>'}</td><td><div class="row"><button class="btn sm" data-ed="${esc(u.email)}">Editar</button>${u.email === eu.email ? '' : `<button class="btn sm" data-at="${esc(u.email)}">${u.ativo ? 'Desativar' : 'Reativar'}</button>`}</div></td></tr>`).join('');
    $$('#ulista [data-ed]').forEach(b => b.onclick = () => formUsuario(usuarios.find(u => u.email === b.dataset.ed)));
    $$('#ulista [data-at]').forEach(b => b.onclick = async () => {
      const u = usuarios.find(x => x.email === b.dataset.at);
      if (u.ativo && !await confirmar('Desativar usuário', `${esc(u.nome)} sai do portal na hora e todos os agentes conectados por essa conta param de funcionar.`, 'Desativar')) return;
      try { await api('/admin/usuarios/' + encodeURIComponent(u.email), {method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ativo: !u.ativo})}); toast(u.ativo ? 'Usuário desativado' : 'Usuário reativado'); carregarAdmin(); } catch (e) { toast(e.message); }
    });
}
async function carregarAplicativos() {
    const [cs, clis] = await Promise.all([api('/admin/conexoes'), api('/admin/clientes')]);
    $('#aclista').innerHTML = cs.length ? cs.map(c => `<tr><td>${esc(c.email)}</td><td>${esc(c.cliente_nome || c.client_id)}</td><td>${escopos(c)}</td><td>${quando(c.ultimo_uso)}</td><td>${situacao(c)}</td><td>${ativa(c) ? `<button class="btn sm" data-arev="${esc(c.id)}">Revogar</button>` : ''}</td></tr>`).join('') : '<tr><td colspan="6" class="muted">Nenhuma conexão ainda.</td></tr>';
    $$('#aclista [data-arev]').forEach(b => b.onclick = async () => {
      if (!await confirmar('Revogar conexão', 'O agente perde o acesso na hora.', 'Revogar')) return;
      try { await api('/admin/conexoes/' + encodeURIComponent(b.dataset.arev), {method: 'DELETE'}); toast('Conexão revogada'); carregarAdmin(); } catch (e) { toast(e.message); }
    });
    clientes = clis;
    const sit = c => c.situacao === 'aguardando' ? '<span class="tag am">Aguardando aprovação</span>' : c.ativo ? '<span class="st-ok">Ativo</span>' : '<span class="st-off">Desativado</span>';
    $('#clilista').innerHTML = clis.length ? clis.map(c => `<tr><td><b>${esc(c.nome)}</b>${c.cadastro === 'automatico' ? '<br><span class="tag am">Registrou-se sozinho</span>' : ''}</td><td><code>${esc(c.client_id)}</code></td><td>${(c.redirect_uris || []).map(u => `<code>${esc(u)}</code>`).join('<br>')}</td><td>${sit(c)}</td><td><div class="row">${c.ativo ? '' : `<button class="btn sm" data-capr="${esc(c.client_id)}">${c.situacao === 'aguardando' ? 'Aprovar' : 'Reativar'}</button>`}<button class="btn sm" data-ced="${esc(c.client_id)}">Editar</button>${c.situacao === 'desativado' ? '' : `<button class="btn sm" data-cdes="${esc(c.client_id)}">${c.situacao === 'aguardando' ? 'Recusar' : 'Desativar'}</button>`}</div></td></tr>`).join('') : '<tr><td colspan="5" class="muted">Nenhum aplicativo cadastrado. Sem isso, nenhum agente consegue pedir acesso.</td></tr>';
    $$('#clilista [data-capr]').forEach(b => b.onclick = async () => {
      const c = clientes.find(x => x.client_id === b.dataset.capr);
      if (!await confirmar('Aprovar aplicativo', `${esc(c.nome)} poderá pedir login às pessoas. Confira se as URIs de retorno são do aplicativo que você espera:<br>${(c.redirect_uris || []).map(u => `<code>${esc(u)}</code>`).join('<br>')}`, 'Aprovar')) return;
      try { await api('/admin/clientes/' + encodeURIComponent(c.client_id) + '/aprovar', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'}); toast('Aplicativo aprovado'); carregarAdmin(); } catch (e) { toast(e.message); }
    });
    $$('#clilista [data-ced]').forEach(b => b.onclick = () => formCliente(clientes.find(c => c.client_id === b.dataset.ced)));
    $$('#clilista [data-cdes]').forEach(b => b.onclick = async () => {
      if (!await confirmar('Desativar aplicativo', 'Ninguém mais consegue autorizar este aplicativo, e as conexões dele param de funcionar.', 'Desativar')) return;
      try { await api('/admin/clientes/' + encodeURIComponent(b.dataset.cdes) + '/desativar', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'}); toast('Aplicativo desativado'); carregarAdmin(); } catch (e) { toast(e.message); }
    });
}
const ACOES = {'documento.aprovar': 'Aprovou documento proposto', 'documento.rejeitar': 'Rejeitou documento proposto', 'mcp.recusado': 'MCP recusou um acesso', 'agente.criar': 'Cadastrou agente', 'agente.editar': 'Alterou agente', 'agente.url.trocar': 'Gerou URL nova de agente', 'agente.url.revogar': 'Revogou URL de agente', 'agente.versao.publicar': 'Publicou versão de agente', 'agente.reverter': 'Reverteu agente', 'agente.proposta': 'Proposta de agente', 'agente.proposta.aprovar': 'Aprovou proposta de agente', 'agente.proposta.rejeitar': 'Rejeitou proposta de agente', 'agente.memoria_local': 'Pediram memória local ao agente', 'agente.estado.erro': 'Agente falhou ao atualizar', 'agente.estado.modificado': 'Agente com arquivos alterados localmente', 'usuario.criar': 'Criou usuário', 'usuario.editar': 'Alterou usuário', 'cliente.salvar': 'Salvou aplicativo', 'cliente.desativar': 'Desativou aplicativo', 'cliente.aprovar': 'Aprovou aplicativo', 'cliente.registrar': 'Aplicativo se registrou', 'conexao.revogar': 'Revogou conexão', 'oauth.autorizar': 'Autorizou agente', 'oauth.negar': 'Negou agente'};
$('#audet').addEventListener('toggle', async e => {
  if (!e.target.open) return;
  try { const r = await api('/admin/auditoria'); $('#aulista').innerHTML = r.map(a => `<tr><td>${quando(a.quando || a.criado_em || a.em)}</td><td>${esc(a.ator)}</td><td>${esc(ACOES[a.acao] || ACOES[a.acao.replace(/^bot\./, 'agente.')] || a.acao)}</td><td>${esc(a.alvo || '')}</td></tr>`).join('') || '<tr><td colspan="4" class="muted">Nada registrado.</td></tr>'; }
  catch (err) { $('#aulista').innerHTML = `<tr><td colspan="4" class="erro">${esc(err.message)}</td></tr>`; }
});

// Árvore de acesso: marcar o cofre dá o cofre inteiro; marcar o setor, o setor inteiro.
function arvoreAcesso(acesso) {
  const tem = (c, s, a) => (acesso || []).some(x => x.cofre === c && (x.setor || null) === (s || null) && (x.atribuicao || null) === (a || null));
  return `<ul>${estrutura.map(c => `<li><label><input type="checkbox" data-c="${esc(c.cofre)}" ${tem(c.cofre) ? 'checked' : ''}><span><b>${esc(c.nome)}</b> <span class="note">cofre inteiro</span></span></label>${c.setores.length ? `<ul>${c.setores.map(s => `<li><label><input type="checkbox" data-c="${esc(c.cofre)}" data-s="${esc(s.setor)}" ${tem(c.cofre, s.setor) ? 'checked' : ''}><span>${esc(s.nome)}</span></label>${s.atribuicoes.length ? `<ul>${s.atribuicoes.map(a => `<li><label><input type="checkbox" data-c="${esc(c.cofre)}" data-s="${esc(s.setor)}" data-a="${esc(a.atribuicao)}" ${tem(c.cofre, s.setor, a.atribuicao) ? 'checked' : ''}><span>${esc(a.nome)}</span></label></li>`).join('')}</ul>` : ''}</li>`).join('')}</ul>` : ''}</li>`).join('')}</ul>`;
}
function ajustarArvore(box) {
  // um nível marcado cobre os de baixo: ficam marcados e travados
  box.querySelectorAll('input').forEach(i => { i.disabled = false; });
  box.querySelectorAll('input:checked').forEach(i => {
    i.closest('li').querySelectorAll(':scope > ul input').forEach(f => { f.checked = true; f.disabled = true; });
  });
}
function lerArvore(box) {
  const out = [];
  box.querySelectorAll('input:checked:not(:disabled)').forEach(i => { const o = {cofre: i.dataset.c}; if (i.dataset.s) o.setor = i.dataset.s; if (i.dataset.a) o.atribuicao = i.dataset.a; out.push(o); });
  return out;
}
function formUsuario(u) {
  const novo = !u;
  const todos = u && u.acesso == null;
  modal(novo ? 'Novo usuário' : 'Editar ' + u.nome, `<form class="uform" id="fu" novalidate>
    <div class="two"><label class="fld">Nome<input id="fun" value="${esc(u?.nome || '')}" required></label><label class="fld">E-mail<input id="fue" type="email" value="${esc(u?.email || '')}" ${novo ? '' : 'disabled'} required></label></div>
    <div class="two"><label class="fld">${novo ? 'Senha inicial' : 'Nova senha'} <span class="note">${novo ? '(mín. 10 caracteres; a pessoa pode trocar depois com o administrador)' : '(deixe vazio para manter)'}</span><input id="fus" type="password" autocomplete="new-password"></label>
    <label class="fld">Papel<select id="fup" class="btn"><option value="membro">Membro: usa o portal e conecta os próprios agentes</option><option value="admin" ${u?.papel === 'admin' ? 'selected' : ''}>Administrador: também gerencia usuários, conexões e aplicativos</option></select></label></div>
    <div class="fld" style="max-width:none"><span style="font-size:13px;font-weight:600">Acesso</span>
     <label class="row" style="font-size:14px;gap:8px"><input type="checkbox" id="futodos" ${todos ? 'checked' : ''} style="width:18px;height:18px;accent-color:var(--am)">Todos os cofres, inclusive os que forem criados depois</label>
     <div class="acesso" id="fua">${arvoreAcesso(u?.acesso)}</div>
     <span class="note">Ler: a pessoa e os agentes dela leem os cofres marcados. Gravar aprendizados: só nas atribuições marcadas. Administradores acessam todos os cofres.</span></div>
    <div class="fld" style="max-width:none"><span style="font-size:13px;font-weight:600">Permissões</span>
     <div class="acesso" id="fuperm">${(permCat || []).map(c => `<label class="row" style="gap:8px;align-items:flex-start;font-size:14px;margin:4px 0"><input type="checkbox" data-p="${esc(c.chave)}" ${(u ? (u.permissoes ?? (u.permissoes_efetivas || [])) : permCat.filter(x => x.padrao_membro).map(x => x.chave)).includes(c.chave) ? 'checked' : ''} style="width:18px;height:18px;accent-color:var(--am)"><span><b>${esc(c.nome)}</b><br><span class="note">${esc(c.descricao)}</span></span></label>`).join('')}</div>
     <span class="note">Cada área do portal que a pessoa pode usar. O servidor confere em toda chamada. Administradores têm todas. Novos membros vêm com o padrão marcado (sem Criar agentes).</span></div>
    <p class="erro" id="fuerr" role="alert"></p>
    <div class="row"><button class="btn pri" type="submit">${novo ? 'Criar usuário' : 'Salvar'}</button><button class="btn" type="button" id="fucancel">Cancelar</button></div>
  </form>`);
  const box = $('#fua'), todosCb = $('#futodos');
  const pbox = $('#fuperm');
  const sinc = () => { const adm = $('#fup').value === 'admin'; if (adm) todosCb.checked = true; todosCb.disabled = adm; pbox.style.opacity = adm ? .4 : 1; pbox.querySelectorAll('input').forEach(i => { i.disabled = adm; if (adm) i.checked = true; }); box.style.opacity = todosCb.checked ? .4 : 1; box.querySelectorAll('input').forEach(i => i.disabled = todosCb.checked); if (!todosCb.checked) ajustarArvore(box); };
  box.addEventListener('change', () => ajustarArvore(box)); todosCb.onchange = sinc; $('#fup').onchange = sinc; sinc();
  $('#fucancel').onclick = () => dlg.close();
  $('#fu').onsubmit = async e => {
    e.preventDefault(); $('#fuerr').textContent = '';
    const corpo = {nome: $('#fun').value.trim(), papel: $('#fup').value, acesso: todosCb.checked ? null : lerArvore(box)};
    if (corpo.papel !== 'admin') corpo.permissoes = [...pbox.querySelectorAll('input:checked')].map(i => i.dataset.p);
    const senha = $('#fus').value;
    if (novo) { corpo.email = $('#fue').value.trim(); corpo.senha = senha; }
    else if (senha) corpo.senha = senha;
    if (!corpo.nome || (novo && !corpo.email)) { $('#fuerr').textContent = 'Preencha nome e e-mail.'; return; }
    if ((novo || senha) && senha.length < 10) { $('#fuerr').textContent = 'A senha precisa de pelo menos 10 caracteres.'; return; }
    if (corpo.acesso && !corpo.acesso.length && !await confirmarSemAcesso()) return;
    try {
      await api(novo ? '/admin/usuarios' : '/admin/usuarios/' + encodeURIComponent(u.email), {method: novo ? 'POST' : 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(corpo)});
      dlg.close(); toast(novo ? 'Usuário criado' : 'Alterações salvas'); carregarAdmin();
      if (!novo && u.email === eu.email) { eu = null; await carregarEu(); }
    } catch (err) { $('#fuerr').textContent = err.message; }
  };
  function confirmarSemAcesso() { $('#fuerr').textContent = 'Marque pelo menos um cofre, setor ou atribuição (ou "Todos os cofres").'; return Promise.resolve(false); }
}
$('#unovo').onclick = () => formUsuario(null);
function formCliente(c) {
  const novo = !c;
  modal(novo ? 'Novo aplicativo' : 'Editar ' + c.nome, `<form class="uform" id="fc" novalidate>
    <div class="two"><label class="fld">Nome<input id="fcn" value="${esc(c?.nome || '')}" placeholder="Ex.: Claude da equipe" required></label><label class="fld">client_id<input id="fci" value="${esc(c?.client_id || '')}" ${novo ? '' : 'disabled'} placeholder="ex.: claude-equipe" required></label></div>
    <label class="fld" style="max-width:none">URIs de retorno <span class="note">(uma por linha; HTTPS ou http://localhost)</span><textarea id="fcu" rows="3">${esc((c?.redirect_uris || []).join('\n'))}</textarea></label>
    <p class="erro" id="fcerr" role="alert"></p>
    <div class="row"><button class="btn pri" type="submit">${novo ? 'Cadastrar' : 'Salvar'}</button><button class="btn" type="button" id="fccancel">Cancelar</button></div>
  </form>`);
  $('#fccancel').onclick = () => dlg.close();
  $('#fc').onsubmit = async e => {
    e.preventDefault(); $('#fcerr').textContent = '';
    const corpo = {client_id: $('#fci').value.trim(), nome: $('#fcn').value.trim(), redirect_uris: $('#fcu').value.split('\n').map(s => s.trim()).filter(Boolean)};
    if (!corpo.client_id || !corpo.nome || !corpo.redirect_uris.length) { $('#fcerr').textContent = 'Preencha nome, client_id e pelo menos uma URI.'; return; }
    try { await api('/admin/clientes', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(corpo)}); dlg.close(); toast(novo ? 'Aplicativo cadastrado' : 'Alterações salvas'); carregarAdmin(); }
    catch (err) { $('#fcerr').textContent = err.message; }
  };
}
$('#clinovo').onclick = () => formCliente(null);

/* ---------------- agentes (catálogo, v0.5) ---------------- */
let nosArvore = null, agenteAtual = null;
const CLIENTES = {openbot: 'OpenBot', grokbot: 'GrokBot', outro: 'Outro cliente'};
const SIT_AGENTE = {ativo: '<span class="st-ok">Ativo</span>', pausado: '<span class="tag am">Pausado</span>', arquivado: '<span class="st-off">Arquivado</span>', aguardando: '<span class="tag am">Aguardando aprovação</span>'};
const json = (corpo, metodo = 'POST') => ({method: metodo, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(corpo)});
async function pegarNos() { if (!nosArvore) nosArvore = await api('/nos'); return nosArvore; }
function nomeNo(n) {
  if (n.documento != null) { for (const c of nosArvore || []) for (const s of c.setores) for (const a of s.atribuicoes) { const d = a.documentos.find(x => x.id === n.documento); if (d) return '📄 ' + d.titulo; } return 'Documento ' + n.documento; }
  const c = (nosArvore || []).find(x => x.cofre === n.cofre), s = c?.setores.find(x => x.setor === n.setor), a = s?.atribuicoes.find(x => x.atribuicao === n.atribuicao);
  return [c?.nome || n.cofre, n.setor && (s?.nome || n.setor), n.atribuicao && (a?.nome || n.atribuicao)].filter(Boolean).join(' › ');
}
const chipsNos = lista => (lista || []).length ? `<div class="chips">${lista.map(n => `<span class="tag">${esc(nomeNo(n))}</span>`).join('')}</div>` : '<span class="muted">Nada</span>';

async function carregarAgentes() {
  $('#blista-v').hidden = false; $('#bdet-v').hidden = true; agenteAtual = null;
  try {
    const [agentes, props] = await Promise.all([api('/agentes'), api('/propostas?situacao=pendente'), pegarNos()]);
    $('#blista').innerHTML = agentes.length ? agentes.map(b => `<tr><td><b>${esc(b.nome)}</b>${b.tipo === 'admin' ? ' <span class="tag am">admin</span>' : ''}<br><span class="note">${esc(b.descricao || b.chave)}${pode('agentes_aprovar') && b.dono !== eu.email ? ' · ' + esc(b.dono) : ''}</span></td><td>${esc(CLIENTES[b.cliente] || b.cliente)}</td><td>${chipsNos(b.consumo)}</td><td>v${b.versao}${b.propostas_pendentes ? `<br><span class="tag am">${b.propostas_pendentes} proposta(s)</span>` : ''}</td><td>${SIT_AGENTE[b.situacao] || esc(b.situacao)}${b.url_ativa ? '' : '<br><span class="st-off">sem URL</span>'}${b.ultima_situacao && b.ultima_situacao !== 'ok' ? `<br><span class="st-venc">${esc(b.ultima_situacao)}</span>` : ''}</td><td>${quando(b.ultimo_acesso)}</td><td><button class="btn sm" data-bab="${b.id}">Abrir</button></td></tr>`).join('') : '<tr><td colspan="7" class="muted">Nenhum agente cadastrado ainda. Clique em Novo agente.</td></tr>';
    $$('#blista [data-bab]').forEach(x => x.onclick = () => abrirAgente(+x.dataset.bab));
    tabelaPropostas($('#bprops'), props, true);
    const sk = await api('/skills-padrao');
    $('#bskills').innerHTML = sk.map(x => `<tr><td><b>${esc(x.nome)}</b></td><td>${esc(x.descricao)}</td><td>${x.editada ? '<span class="tag am">Ajustado pelo admin</span>' : '<span class="note">Texto padrão do Fóton</span>'}</td><td><div class="row"><button class="btn sm" data-skver="${esc(x.nome)}">${pode('skills_padrao') ? 'Ver e ajustar' : 'Ver'}</button></div></td></tr>`).join('');
    $$('#bskills [data-skver]').forEach(b => b.onclick = () => formSkillPadrao(sk.find(x => x.nome === b.dataset.skver)));
  } catch (e) { if (e instanceof NaoAutenticado) { location.hash = 'login'; return; } $('#blista').innerHTML = `<tr><td colspan="7" class="erro">${esc(e.message)}</td></tr>`; }
}
function formSkillPadrao(x) {
  const adm = pode('skills_padrao');
  modal('Skill padrão: ' + x.nome, `<form class="uform" id="fsk" novalidate>
    <p class="note">Todo agente recebe esta skill no manifesto, no pacote e em <code>meu_agente</code>, e a segue quando alguém pede para criar um agente. ${adm ? 'Ao salvar, todos os agentes recebem o texto novo na próxima consulta.' : 'Só um administrador ajusta o texto.'}</p>
    <label class="fld" style="max-width:none">Texto<textarea id="fskc" rows="22" ${adm ? '' : 'readonly'}>${esc(x.conteudo)}</textarea></label>
    <p class="erro" id="fskerr" role="alert"></p>
    <div class="row">${adm ? '<button class="btn pri" type="submit">Salvar</button>' + (x.editada ? '<button class="btn" type="button" id="fskrest">Restaurar texto padrão</button>' : '') : ''}<button class="btn" type="button" id="fskx">Fechar</button></div>
  </form>`);
  $('#fskx').onclick = () => dlg.close();
  $('#fsk').onsubmit = async e => { e.preventDefault(); if (!adm) return; try { await api('/skills-padrao/' + encodeURIComponent(x.nome), json({conteudo: $('#fskc').value}, 'PUT')); dlg.close(); toast('Skill salva'); carregarAgentes(); } catch (err) { $('#fskerr').textContent = err.message; } };
  if ($('#fskrest')) $('#fskrest').onclick = async () => { if (!await confirmar('Restaurar', 'Volta ao texto padrão do Fóton.', 'Restaurar')) return; try { await api('/skills-padrao/' + encodeURIComponent(x.nome), {method: 'DELETE'}); dlg.close(); toast('Texto padrão restaurado'); carregarAgentes(); } catch (err) { toast(err.message); } };
}
const ORIGEM_DOC = {rotina: 'Rotina nova', aprendizado: 'Aprendizado'};
async function carregarRevisao() {
  try {
    const lista = await api('/revisao');
    $('#rvlista').innerHTML = lista.length ? lista.map(d => `<tr><td><b>${esc(d.titulo)}</b><br><span class="tag am">${esc(ORIGEM_DOC[d.origem] || d.origem)}</span></td><td>${esc([d.cofre, d.setor_nome || d.setor, d.atribuicao_nome || d.atribuicao].filter(Boolean).join(' › '))}</td><td>${esc(d.autor || '—')}</td><td>${quando(d.atualizado_em)}</td><td><button class="btn sm pri" data-rvver="${d.id}">Ler e decidir</button></td></tr>`).join('') : '<tr><td colspan="5" class="muted">Nada aguardando revisão.</td></tr>';
    $$('#rvlista [data-rvver]').forEach(b => b.onclick = () => revisarDocumento(lista.find(d => d.id === +b.dataset.rvver)));
  } catch (e) { $('#rvlista').innerHTML = `<tr><td colspan="5" class="erro">${esc(e.message)}</td></tr>`; }
}
async function revisarDocumento(d) {
  let doc;
  try { doc = await api('/documentos/' + d.id); } catch (e) { toast(e.message); return; }
  modal('Revisar: ' + d.titulo, `<p class="note">${esc(ORIGEM_DOC[d.origem] || d.origem)} · proposto por <b>${esc(d.autor || '—')}</b> · ${esc([d.cofre, d.setor_nome || d.setor, d.atribuicao_nome || d.atribuicao].filter(Boolean).join(' › '))} · ${quando(d.atualizado_em)}</p>
    <pre style="white-space:pre-wrap;max-height:48vh;overflow:auto">${esc(doc.conteudo)}</pre>
    <label class="fld" style="max-width:none">Motivo <span class="note">(opcional, fica na auditoria)</span><input id="rvmot" maxlength="500"></label>
    <p class="erro" id="rverr" role="alert"></p>
    <div class="row"><button class="btn pri" id="rvapr">Aprovar</button><button class="btn" id="rvrej">Rejeitar</button><button class="btn" id="rvx">Fechar</button></div>`);
  $('#rvx').onclick = () => dlg.close();
  const decidir = async aprovar => { try { await api(`/revisao/${d.id}/decidir`, json({aprovar, motivo: $('#rvmot').value.trim()})); dlg.close(); toast(aprovar ? 'Documento aprovado' : 'Documento rejeitado'); carregarRevisao(); } catch (e) { $('#rverr').textContent = e.message; } };
  $('#rvapr').onclick = () => decidir(true);
  $('#rvrej').onclick = () => decidir(false);
}
function tabelaPropostas(alvo, props, comAgente) {
  const col = comAgente ? 5 : 4;
  alvo.innerHTML = props.length ? props.map(p => `<tr>${comAgente ? `<td><b>${esc(p.agente_nome)}</b></td>` : ''}<td><b>${esc(p.titulo)}</b><br><span class="note">${p.definicao ? 'Com definição nova' : 'Só texto'} · sobre a v${p.base_versao}</span>${comAgente ? '' : `<br>${p.situacao === 'pendente' ? '<span class="tag am">Pendente</span>' : p.situacao === 'aprovada' ? `<span class="st-ok">Aprovada${p.versao_criada ? ' (v' + p.versao_criada + ')' : ''}</span>` : '<span class="st-off">Rejeitada</span>'}${p.decidido_por ? ` <span class="note">por ${esc(p.decidido_por)}</span>` : ''}`}</td><td>${esc(p.autor)}</td><td>${quando(p.criado_em)}</td><td><div class="row"><button class="btn sm" data-pver="${p.id}">Ver</button>${pode('agentes_aprovar') && p.situacao === 'pendente' ? `<button class="btn sm pri" data-papr="${p.id}">Aprovar</button><button class="btn sm" data-prej="${p.id}">Rejeitar</button>` : ''}</div></td></tr>`).join('') : `<tr><td colspan="${col}" class="muted">Nenhuma proposta.</td></tr>`;
  const achar = id => props.find(p => p.id === +id);
  alvo.querySelectorAll('[data-pver]').forEach(b => b.onclick = () => { const p = achar(b.dataset.pver); modal('Proposta: ' + p.titulo, `<p class="muted" style="margin-bottom:10px">${esc(p.descricao || '(sem descrição)')}</p>${p.definicao ? `<pre>${esc(JSON.stringify(p.definicao, null, 2))}</pre>` : ''}`); });
  alvo.querySelectorAll('[data-papr],[data-prej]').forEach(b => b.onclick = async () => {
    const aprovar = !!b.dataset.papr, p = achar(b.dataset.papr || b.dataset.prej);
    if (!await confirmar(aprovar ? 'Aprovar proposta' : 'Rejeitar proposta', aprovar ? (p.definicao ? 'Publica uma versão nova do agente. As instalações recebem na próxima consulta diária.' : 'Marca a proposta como aceita. Ela não traz definição: edite o agente para aplicar.') : 'A proposta fica registrada como rejeitada.', aprovar ? 'Aprovar' : 'Rejeitar')) return;
    try { const r = await api(`/propostas/${p.id}/decidir`, json({aprovar})); toast(aprovar ? (r.versao ? 'Publicada a versão ' + r.versao : 'Proposta aceita') : 'Proposta rejeitada'); agenteAtual ? abrirAgente(agenteAtual.id) : carregarAgentes(); } catch (e) { toast(e.message); }
  });
}

async function abrirAgente(id) {
  try {
    await pegarNos();
    const b = agenteAtual = await api('/agentes/' + id);
    $('#blista-v').hidden = true; const v = $('#bdet-v'); v.hidden = false;
    const adm = pode('agentes_aprovar'), aprovaCadastro = adm && pode('agentes_criar');
    const edita = pode('agentes_editar') && (eu.papel === 'admin' || b.dono === eu.email);
    v.innerHTML = `<div class="row" style="justify-content:space-between;align-items:flex-start"><div><button class="btn sm" id="bvolta">← Todos os agentes</button><h2 style="font-size:28px;margin:10px 0 4px">${esc(b.nome)} ${b.tipo === 'admin' ? '<span class="tag am">admin</span>' : ''}</h2><p class="muted">${esc(b.descricao || '')}</p><p class="note">${esc(CLIENTES[b.cliente] || b.cliente)} · versão ${b.versao} · ${SIT_AGENTE[b.situacao] || esc(b.situacao)} · dono ${esc(b.dono_nome)}</p></div>
      <div class="row" style="flex-wrap:wrap;justify-content:flex-end">${edita ? '<button class="btn" id="bedc">Editar cadastro</button><button class="btn" id="bedd">Editar instruções</button>' : ''}<button class="btn" id="bprev">Ver pacote</button>${edita ? `<button class="btn" id="burl">${b.url_ativa ? 'Gerar URL nova' : 'Gerar URL'}</button>${b.url_ativa ? '<button class="btn" id="brev">Revogar URL</button>' : ''}<button class="btn" id="bpausa">${b.situacao === 'ativo' ? 'Pausar' : 'Ativar'}</button>${b.situacao !== 'arquivado' ? '<button class="btn" id="barq">Arquivar</button>' : ''}` : ''}</div></div>
     <div class="two" style="margin-top:14px">
      <div class="card" style="padding:16px"><h3 style="font-size:16px;margin-bottom:8px">URL do agente</h3>${b.url_ativa ? `<p class="note">Ativa desde ${quando(b.token_criado_em)} (começa com <code>${esc(b.token_prefixo)}…</code>). A URL completa só aparece quando é gerada. Perdeu? Gere uma nova: a anterior para na hora.</p>` : '<p class="st-off">Sem URL: o agente não consegue se conectar.</p>'}<p class="note" style="margin-top:8px">Último contato: ${quando(b.ultimo_acesso)}${b.ultima_situacao ? ` · informou <b>${esc(b.ultima_situacao)}</b>${b.ultima_mensagem ? ': ' + esc(b.ultima_mensagem) : ''}` : ''}</p></div>
      <div class="card" style="padding:16px"><h3 style="font-size:16px;margin-bottom:8px">O que consome do Fóton</h3>${chipsNos(b.consumo)}<p class="note" style="margin-top:8px">${b.documentos.length} documento(s) hoje. Grava aprendizados em: ${b.gravacao ? esc(nomeNo(b.gravacao)) : 'não grava'}.</p></div>
     </div>
     ${b.situacao === 'aguardando' ? `<div class="card warn"><span>◆</span><span><b>Cadastrado por um agente, aguardando aprovação.</b> Ele ainda não tem URL nem acesso ao conhecimento. ${aprovaCadastro ? 'Confira as instruções e credenciais abaixo, escolha o que ele consome em Editar cadastro e aprove.' : 'Um administrador precisa aprovar.'}</span>${aprovaCadastro ? '<span class="row" style="flex-wrap:wrap;flex:0 0 auto"><button class="btn pri" id="bapro">Aprovar e gerar URL</button><button class="btn" id="brecu">Recusar</button></span>' : ''}</div>` : ''}
     <div class="card warn"><span>◆</span><span>${esc(b.regra_de_ouro)}</span></div>
     <div class="card" style="padding:16px"><h3 style="font-size:16px;margin-bottom:8px">Como conectar ao ${esc(CLIENTES[b.cliente] || 'cliente')}</h3><p class="note">${esc(b.como_conectar.resumo)}</p>${[['Caminho 1: URL do agente', b.como_conectar.caminho_1_url_do_agente], ['Caminho 2: login da pessoa', b.como_conectar.caminho_2_login_da_pessoa]].map(([t, c]) => `<h4 style="margin-top:10px">${t}</h4><p class="note">${esc(c.quando_usar)}</p>${c.aviso ? `<p class="note"><b>${esc(c.aviso)}</b></p>` : ''}<ol style="margin:6px 0 0 18px" class="note">${c.passos.map(x => `<li>${esc(x)}</li>`).join('')}</ol>`).join('')}<h4 style="margin-top:10px">Depois de conectar</h4><ul class="note" style="margin-left:18px">${b.como_conectar.depois_de_conectar.map(x => `<li>${esc(x)}</li>`).join('')}</ul><p class="note" style="margin-top:8px">${esc(b.como_conectar.sem_mcp)}</p><h4 style="margin-top:10px">Skill padrão para criar agentes</h4><p class="note">Todo agente recebe a skill <code>criar-agente</code> (entrevista de perguntas, uma por vez, antes de submeter um agente novo). <button class="btn sm" id="bskp" type="button">Ver${adm ? ' e ajustar' : ''}</button></p><h4 style="margin-top:10px">Permissões mínimas recomendadas</h4><ul class="note" style="margin-left:18px">${b.permissoes_recomendadas.map(x => `<li>${esc(x)}</li>`).join('')}</ul><p class="note" style="margin-top:8px"><b>A URL é uma credencial.</b> Não cole em chats nem documentos. Se vazar, use <b>Gerar URL nova</b> (a antiga para na hora) ou <b>Revogar URL</b>.</p></div>
     <div class="card" style="padding:16px"><h3 style="font-size:16px;margin-bottom:8px">Instruções publicadas (v${b.versao})</h3><p style="white-space:pre-wrap">${esc(b.definicao.instrucoes || '(sem instruções)')}</p>${b.definicao.regras.length ? `<h4 style="margin-top:10px">Regras</h4><ul>${b.definicao.regras.map(r => `<li>${esc(r)}</li>`).join('')}</ul>` : ''}${b.definicao.skills.length ? `<h4 style="margin-top:10px">Skills</h4><ul>${b.definicao.skills.map(s => `<li><b>${esc(s.nome)}</b>: ${esc(s.descricao)}</li>`).join('')}</ul>` : ''}${b.definicao.observacoes ? `<h4 style="margin-top:10px">Observações para o agente</h4><p style="white-space:pre-wrap">${esc(b.definicao.observacoes)}</p>` : ''}<h4 style="margin-top:10px">Credenciais necessárias</h4>${(b.definicao.credenciais || []).length ? `<ul>${b.definicao.credenciais.map(c => `<li><b>${esc(c.nome)}</b> (${c.obrigatoria === false ? 'opcional' : 'obrigatória'}; ${esc(TIPOS_CRED[c.tipo || 'login'])}${c.servico ? '; ' + esc(c.servico) : ''}; ${c.quantidade === 'variavel' ? 'quantidade variável' : 'quantidade ' + esc(c.quantidade || 1)}): ${esc(c.descricao)}${c.onde_obter ? ' Onde obter: ' + esc(c.onde_obter) + '.' : ''}${c.escopo_minimo ? ' Escopo mínimo: ' + esc(c.escopo_minimo) + '.' : ''}</li>`).join('')}</ul>` : '<p class="note">Nenhuma declarada.</p>'}<p class="note">O agente pede estes valores à pessoa antes de operar e os guarda só no cofre do cliente. O Fóton nunca os recebe.</p><p class="note" style="margin-top:8px">Autonomia: ${esc(b.definicao.autonomia)}</p></div>
     <h3 style="font-size:17px">Propostas de melhoria</h3>
     <div class="card" style="overflow:auto"><table class="stack"><thead><tr><th>Proposta</th><th>Autor</th><th>Quando</th><th></th></tr></thead><tbody id="bdprops"></tbody></table></div>
     <h3 style="font-size:17px">Histórico de versões</h3>
     <div class="card" style="overflow:auto"><table class="stack"><thead><tr><th>Versão</th><th>O que mudou</th><th>Autor</th><th>Quando</th><th></th></tr></thead><tbody>${b.versoes.map(x => `<tr><td>v${x.numero}${x.numero === b.versao ? ' <span class="st-ok">em uso</span>' : ''}</td><td>${esc(x.nota)} <span class="note">(${esc(x.origem)})</span></td><td>${esc(x.autor)}</td><td>${quando(x.criado_em)}</td><td><div class="row"><button class="btn sm" data-vver="${x.numero}">Ver</button>${adm && x.numero !== b.versao ? `<button class="btn sm" data-vrev="${x.numero}">Reverter para esta</button>` : ''}</div></td></tr>`).join('')}</tbody></table></div>
     <details class="card"><summary>Documentos que o agente consome hoje (${b.documentos.length})</summary><ul style="padding-top:10px">${b.documentos.map(d => `<li>${esc(d.titulo)} <span class="note">${esc([d.cofre, d.setor, d.atribuicao].filter(Boolean).join(' › '))}${d.status === 'pendente' ? ' · pendente' : ''}</span></li>`).join('') || '<li class="muted">Nenhum.</li>'}</ul></details>`;
    tabelaPropostas($('#bdprops'), b.propostas, false);
    $('#bvolta').onclick = carregarAgentes;
    $('#bskp').onclick = async () => { try { const sk = await api('/skills-padrao'); formSkillPadrao(sk[0]); } catch (e) { toast(e.message); } };
    if ($('#bapro')) $('#bapro').onclick = async () => { try { const r = await api(`/agentes/${b.id}/aprovar`, json({})); mostrarUrl(r.url, b); abrirAgente(b.id); } catch (e) { toast(e.message); } };
    if ($('#brecu')) $('#brecu').onclick = async () => { if (!await confirmar('Recusar agente', 'O cadastro é arquivado e nenhuma URL é gerada.', 'Recusar')) return; try { await api(`/agentes/${b.id}/recusar`, json({})); abrirAgente(b.id); } catch (e) { toast(e.message); } };
    if ($('#bedc')) $('#bedc').onclick = () => formAgente(b);
    if ($('#bedd')) $('#bedd').onclick = () => formDefinicao(b);
    $('#bprev').onclick = async () => { try { const p = await api(`/agentes/${b.id}/previa`); modal('Pacote para ' + (CLIENTES[p.cliente] || p.cliente), `<p class="note" style="margin-bottom:10px">${p.formato_suposto ? 'Formato SUPOSTO: o formato real do cliente ainda não foi confirmado. ' : ''}${esc(p.memoria_local || '')}</p>${p.arquivos.map(a => `<h4>${esc(a.caminho)}</h4><pre>${esc(a.conteudo)}</pre>`).join('')}`); } catch (e) { toast(e.message); } };
    if ($('#burl')) $('#burl').onclick = async () => { if (b.url_ativa && !await confirmar('Gerar URL nova', 'A URL atual para de funcionar na hora. Você vai precisar entregar a nova ao cliente do agente.', 'Gerar')) return; try { const r = await api(`/agentes/${b.id}/url`, json({})); mostrarUrl(r.url, b); abrirAgente(b.id); } catch (e) { toast(e.message); } };
    if ($('#brev')) $('#brev').onclick = async () => { if (!await confirmar('Revogar URL', 'O agente perde o acesso ao Fóton na hora, inclusive ao MCP.', 'Revogar')) return; try { await api(`/agentes/${b.id}/url`, {method: 'DELETE'}); toast('URL revogada'); abrirAgente(b.id); } catch (e) { toast(e.message); } };
    if ($('#bpausa')) $('#bpausa').onclick = async () => { try { await api('/agentes/' + b.id, json({situacao: b.situacao === 'ativo' ? 'pausado' : 'ativo'}, 'PATCH')); abrirAgente(b.id); } catch (e) { toast(e.message); } };
    if ($('#barq')) $('#barq').onclick = async () => { if (!await confirmar('Arquivar agente', 'O agente para de funcionar e sai das listas de uso. O histórico fica guardado.', 'Arquivar')) return; try { await api('/agentes/' + b.id, json({situacao: 'arquivado'}, 'PATCH')); abrirAgente(b.id); } catch (e) { toast(e.message); } };
    $$('#bdet-v [data-vver]').forEach(x => x.onclick = async () => { try { const ver = await api(`/agentes/${b.id}/versoes/${x.dataset.vver}`); modal('Versão ' + ver.numero, `<pre>${esc(JSON.stringify(ver.definicao, null, 2))}</pre>`); } catch (e) { toast(e.message); } });
    $$('#bdet-v [data-vrev]').forEach(x => x.onclick = async () => { if (!await confirmar('Reverter', `Cria uma versão nova com o conteúdo da v${x.dataset.vrev}. As instalações recebem na próxima consulta.`, 'Reverter')) return; try { const r = await api(`/agentes/${b.id}/reverter`, json({para: +x.dataset.vrev})); toast('Publicada a versão ' + r.versao); abrirAgente(b.id); } catch (e) { toast(e.message); } });
    window.scrollTo(0, 0);
  } catch (e) { toast(e.message); }
}

function mostrarUrl(url, b) {
  modal('URL do agente ' + b.nome, `<p style="margin-bottom:10px"><b>Copie agora:</b> por segurança, a URL completa não aparece de novo. Quem tiver esta URL fala com o Fóton como este agente.</p>
   <div class="card url"><code id="burlv" style="word-break:break-all">${esc(url)}</code></div>
   <ol style="margin:12px 0 0 18px" class="note"><li>No ${esc(CLIENTES[b.cliente] || 'cliente')}, informe esta URL como origem do agente (o manifesto traz instruções, regras, skills e o endereço do MCP: <code>…/mcp</code>).</li><li>Desligue a memória local do cliente (regra de ouro).</li><li>O agente consulta a URL uma vez por dia e só baixa o que mudou.</li><li>Abrir a URL só lê a configuração. Para o agente buscar conhecimento e propor melhorias, conecte também o MCP (<code>…/mcp</code>) no cliente.</li><li><b>Não cole esta URL em chats, e-mails ou documentos.</b> Se vazar, volte aqui e use Gerar URL nova ou Revogar URL: a antiga para de funcionar na hora.</li></ol>`, url);
}

// Seletor de nós: cofre > setor > atribuição > documento, com busca. Marcar um nível cobre os de baixo.
function arvoreNos(consumo) {
  const tem = (c, s, a) => (consumo || []).some(x => x.cofre === c && (x.setor || null) === (s || null) && (x.atribuicao || null) === (a || null));
  const temDoc = id => (consumo || []).some(x => x.documento === id);
  const docs = lista => lista.length ? `<ul>${lista.map(d => `<li data-txt="${esc(d.titulo.toLowerCase())}"><label><input type="checkbox" data-d="${d.id}" ${temDoc(d.id) ? 'checked' : ''}><span>📄 ${esc(d.titulo)}${d.status === 'pendente' ? ' <span class="note">pendente</span>' : ''}</span></label></li>`).join('')}</ul>` : '';
  return `<ul>${nosArvore.map(c => `<li data-txt="${esc(c.nome.toLowerCase())}"><label><input type="checkbox" data-c="${esc(c.cofre)}" ${tem(c.cofre) ? 'checked' : ''}><span><b>${esc(c.nome)}</b> <span class="note">cofre inteiro</span></span></label>${c.setores.length ? `<ul>${c.setores.map(s => `<li data-txt="${esc((s.nome || '').toLowerCase())}"><label>${s.setor ? `<input type="checkbox" data-c="${esc(c.cofre)}" data-s="${esc(s.setor)}" ${tem(c.cofre, s.setor) ? 'checked' : ''}>` : ''}<span>${esc(s.nome)}</span></label>${s.atribuicoes.length ? `<ul>${s.atribuicoes.map(a => `<li data-txt="${esc((a.nome || '').toLowerCase())}"><label>${a.atribuicao && s.setor ? `<input type="checkbox" data-c="${esc(c.cofre)}" data-s="${esc(s.setor)}" data-a="${esc(a.atribuicao)}" ${tem(c.cofre, s.setor, a.atribuicao) ? 'checked' : ''}>` : ''}<span>${esc(a.nome)}</span></label>${docs(a.documentos)}</li>`).join('')}</ul>` : ''}</li>`).join('')}</ul>` : ''}</li>`).join('')}</ul>`;
}
function lerNos(box) {
  const out = [];
  box.querySelectorAll('input:checked:not(:disabled)').forEach(i => { if (i.dataset.d) { out.push({documento: +i.dataset.d}); return; } const o = {cofre: i.dataset.c}; if (i.dataset.s) o.setor = i.dataset.s; if (i.dataset.a) o.atribuicao = i.dataset.a; out.push(o); });
  return out;
}
function filtrarNos(box, termo) {
  termo = termo.trim().toLowerCase();
  box.querySelectorAll('li').forEach(li => li.hidden = false);
  if (!termo) return;
  [...box.querySelectorAll('li')].reverse().forEach(li => { const casa = (li.dataset.txt || '').includes(termo), filho = [...li.querySelectorAll(':scope > ul > li')].some(f => !f.hidden); li.hidden = !(casa || filho); });
}
function opcoesGravacao(atual) {
  const ops = ['<option value="">Não grava aprendizados</option>'];
  const marca = v => (atual && JSON.stringify(atual) === v ? ' selected' : '');
  nosArvore.forEach(c => c.setores.forEach(s => {
    if (!s.setor) return;
    if (s.grava) { const v = JSON.stringify({cofre: c.cofre, setor: s.setor}); ops.push(`<option value='${esc(v)}'${marca(v)}>${esc(c.nome)} › ${esc(s.nome)} (setor inteiro: raiz e todas as atribuições)</option>`); }
    s.atribuicoes.forEach(a => { if (!a.atribuicao || !a.grava) return; const v = JSON.stringify({cofre: c.cofre, setor: s.setor, atribuicao: a.atribuicao}); ops.push(`<option value='${esc(v)}'${marca(v)}>${esc(c.nome)} › ${esc(s.nome)} › ${esc(a.nome)}</option>`); });
  }));
  return ops.join('');
}
async function formAgente(b) {
  await pegarNos();
  const novo = !b;
  let apps = [];
  if (eu.papel === 'admin') { try { apps = (await api('/admin/clientes')).filter(c => c.ativo); } catch (e) {} }
  const sec = t => `<h4 style="margin:14px 0 4px;font-size:14px;border-bottom:1px solid var(--bd,#2a3340);padding-bottom:4px">${t}</h4>`;
  modal(novo ? 'Novo agente' : 'Editar ' + b.nome, `<form class="uform" id="fb" novalidate>
    ${sec('1. Identificação')}
    <div class="two"><label class="fld">Nome<input id="fbn" value="${esc(b?.nome || '')}" placeholder="Ex.: Assistente de contas a pagar" required></label>
    <label class="fld">Serviço<select id="fbc" class="btn">${Object.entries(CLIENTES).map(([k, v]) => `<option value="${k}" ${b?.cliente === k ? 'selected' : ''}>${v}</option>`).join('')}</select></label></div>
    <label class="fld" style="max-width:none">Descrição<input id="fbd" value="${esc(b?.descricao || '')}" placeholder="Para que serve este agente"></label>
    ${eu.papel === 'admin' ? `<label class="fld" style="max-width:none">Tipo<select id="fbt" class="btn"><option value="normal">Normal: propostas do agente esperam aprovação</option><option value="admin" ${b?.tipo === 'admin' ? 'selected' : ''}>Admin: propostas do agente são aprovadas na hora</option></select></label>` : ''}
    ${sec('2. O que consome da memória do Fóton')}
    <div class="fld" style="max-width:none">
     <div class="inp"><input id="fbq" type="search" placeholder="Buscar cofre, setor, atribuição ou documento…"></div>
     <div class="acesso" id="fbnos" style="max-height:340px">${arvoreNos(b?.consumo)}</div>
     <span class="note">O agente só encontra no MCP e só recebe no manifesto o que estiver marcado. Marcar um nível inclui tudo abaixo dele, inclusive documentos novos.</span></div>
    <label class="fld" style="max-width:none">Onde grava aprendizados<select id="fbg" class="btn">${opcoesGravacao(b?.gravacao)}</select></label>
    ${eu.papel === 'admin' ? `<label class="fld" style="max-width:none">Aplicativo OAuth vinculado <span class="note">(opcional: para clientes que entram por login OAuth em vez da URL)</span><select id="fbo" class="btn"><option value="">Nenhum</option>${apps.map(c => `<option value="${esc(c.client_id)}" ${b?.oauth_client_id === c.client_id ? 'selected' : ''}>${esc(c.nome)} (${esc(c.client_id)})</option>`).join('')}</select></label>` : ''}
    <div class="card warn" id="fbperm" style="margin-top:10px"></div>
    ${novo ? `${sec('3. Credenciais necessárias')}${credEditor([])}
    ${sec('4. Observações para o agente')}${REGRA_FIXA}
    <label class="fld" style="max-width:none">Observações <span class="note">(linguagem natural; entram nas regras depois da regra de ouro)</span><textarea id="fbo2" rows="3" placeholder="Ex.: Responda sempre em português, de forma objetiva."></textarea></label>
    <label class="fld" style="max-width:none">Instruções iniciais <span class="note">(o resto você completa depois em Editar instruções)</span><textarea id="fbi" rows="4" placeholder="Você apoia a equipe de ... Use sempre o Fóton para ..."></textarea></label>` : ''}
    <p class="erro" id="fberr" role="alert"></p>
    <div class="row"><button class="btn pri" type="submit">${novo ? 'Cadastrar e gerar URL' : 'Salvar'}</button><button class="btn" type="button" id="fbcancel">Cancelar</button></div>
  </form>`);
  if (novo) credLigar();
  const perm = () => { const adm = ($('#fbt')?.value || 'normal') === 'admin'; $('#fbperm').innerHTML = '<b>Permissões mínimas recomendadas no ' + esc(CLIENTES[$('#fbc').value] || 'cliente') + '</b><ul style="margin:6px 0 0 18px">' + (adm ? PERM.admin : PERM.normal).concat(PERM.sensivel).map(x => `<li>${esc(x)}</li>`).join('') + '</ul>'; };
  perm(); $('#fbc').onchange = perm; if ($('#fbt')) $('#fbt').onchange = perm;
  const box = $('#fbnos');
  const ajustar = () => { box.querySelectorAll('input').forEach(i => { i.disabled = false; }); box.querySelectorAll('input:checked').forEach(i => i.closest('li').querySelectorAll(':scope > ul input').forEach(f => { f.checked = true; f.disabled = true; })); };
  box.addEventListener('change', ajustar); ajustar();
  $('#fbq').oninput = e => filtrarNos(box, e.target.value);
  $('#fbcancel').onclick = () => dlg.close();
  $('#fb').onsubmit = async e => {
    e.preventDefault(); $('#fberr').textContent = '';
    const corpo = {nome: $('#fbn').value.trim(), descricao: $('#fbd').value.trim(), cliente: $('#fbc').value, consumo: lerNos(box), gravacao: $('#fbg').value ? JSON.parse($('#fbg').value) : null};
    if ($('#fbt')) corpo.tipo = $('#fbt').value;
    if ($('#fbo') && !novo) corpo.oauth_client_id = $('#fbo').value || null;
    if (novo) corpo.definicao = {instrucoes: $('#fbi').value, credenciais: credLer(), observacoes: $('#fbo2').value.trim()};
    if (corpo.nome.length < 3) { $('#fberr').textContent = 'Dê um nome ao agente (mín. 3 caracteres).'; return; }
    if (!corpo.consumo.length) { $('#fberr').textContent = 'Marque pelo menos um cofre, setor, atribuição ou documento.'; return; }
    try {
      const r = await api(novo ? '/agentes' : '/agentes/' + b.id, json(corpo, novo ? 'POST' : 'PATCH'));
      if (novo) { mostrarUrl(r.url, r); abrirAgente(r.id); } else { dlg.close(); toast('Cadastro salvo'); abrirAgente(b.id); }
    } catch (err) { $('#fberr').textContent = err.message; }
  };
}
const PERM = {normal: ['Dê ao agente só a pasta de trabalho dele; não libere o computador inteiro nem outras pastas.', 'Libere só as ferramentas de que ele precisa (por exemplo, leitura), sem executar comandos livres.', 'Ações com efeito fora (enviar mensagem, pagar, dar baixa, transmitir) sempre pedem confirmação humana.'], admin: ['Agente admin só edita a própria definição e cadastra agentes novos como pendentes: uma pessoa aprova no portal.', 'Mesmo assim, restrinja o computador à pasta de trabalho e não deixe o agente mexer em configurações do serviço.', 'Nunca dê a ele acesso ao cofre de senhas de outras pessoas.'], sensivel: ['Se o agente usa credenciais (e-mail, banco, ERP): use contas com o menor escopo possível e não compartilhe o cofre entre pessoas diferentes.']};
const TIPOS_CRED = {login: 'Login (usuário e senha)', chave_api: 'Chave de API', token: 'Token', outro: 'Outro'};
const credLinha = c => `<div class="credrow" data-oe="${esc(c.onde_obter || '')}" data-em="${esc(c.escopo_minimo || '')}" style="display:grid;grid-template-columns:1fr 1fr 1.2fr 1fr 90px 110px auto;gap:6px;margin-bottom:6px">
  <input class="cn" placeholder="Nome (ex.: Contas de e-mail)" value="${esc(c.nome || '')}" maxlength="80" title="Nome para a pessoa entender; o cofre do cliente não guarda nome de item">
  <input class="cs" placeholder="Serviço ou site (ex.: Gmail)" value="${esc(c.servico || '')}" maxlength="200">
  <input class="cd" placeholder="Para que serve" value="${esc(c.descricao || '')}" maxlength="500">
  <select class="ct btn">${Object.entries(TIPOS_CRED).map(([k, v]) => `<option value="${k}" ${(c.tipo || 'login') === k ? 'selected' : ''}>${v}</option>`).join('')}</select>
  <input class="cq" placeholder="Qtd." value="${esc(c.quantidade === undefined ? '1' : c.quantidade === 'variavel' ? 'variável' : String(c.quantidade))}" title="Número, ou &quot;variável&quot; quando a pessoa decide quantas (ex.: contas de e-mail)">
  <select class="co btn"><option value="1">Obrigatória</option><option value="0" ${c.obrigatoria === false ? 'selected' : ''}>Opcional</option></select>
  <button type="button" class="btn cx" title="Remover">✕</button></div>`;
function credEditor(lista) {
  return `<div class="fld" style="max-width:none"><span style="font-size:13px;font-weight:600">Credenciais necessárias</span>
    <span class="note">Descreva cada credencial por serviço ou site, tipo e quantidade (use “variável” quando a pessoa decide quantas, como contas de e-mail a monitorar). O agente pede à pessoa antes de operar e confere o cofre do cliente por site e usuário, não por nome de item. Quem guarda é o próprio OpenBot ou GrokBot, em cada máquina. <b>Não existe campo de valor: o valor nunca é guardado no Fóton</b> (texto com cara de senha ou chave é recusado).</span>
    <div id="credbox">${(lista || []).map(credLinha).join('')}</div>
    <div><button type="button" class="btn" id="credadd">+ Adicionar credencial</button></div></div>`;
}
function credLigar() {
  const box = $('#credbox');
  box.addEventListener('click', e => { if (e.target.classList.contains('cx')) e.target.closest('.credrow').remove(); });
  $('#credadd').onclick = () => { box.insertAdjacentHTML('beforeend', credLinha({})); box.lastElementChild.querySelector('.cn').focus(); };
}
function credLer() {
  return [...document.querySelectorAll('#credbox .credrow')].map(r => ({nome: r.querySelector('.cn').value.trim(), descricao: r.querySelector('.cd').value.trim(),
    onde_obter: r.dataset.oe, escopo_minimo: r.dataset.em, obrigatoria: r.querySelector('.co').value === '1', servico: r.querySelector('.cs').value.trim(), tipo: r.querySelector('.ct').value,
    quantidade: /^vari/i.test(r.querySelector('.cq').value.trim()) ? 'variavel' : (parseInt(r.querySelector('.cq').value, 10) || 1)})).filter(c => c.nome || c.descricao);
}
const REGRA_FIXA = `<div class="fld" style="max-width:none"><span style="font-size:13px;font-weight:600">Regra de ouro (fixa)</span><p class="note" style="border-left:3px solid var(--sol,#f5b800);padding-left:10px">Toda a memória e todas as instruções do agente vêm do Fóton: ele não grava memória local e orienta a subir no portal. Esta regra vai sempre primeiro e não é editável; as observações abaixo entram depois dela.</p></div>`;
function formDefinicao(b) {
  const d = b.definicao, adm = pode('agentes_aprovar');
  modal('Instruções de ' + b.nome, `<form class="uform" id="fd" novalidate>
    <p class="note">${adm ? 'Como administrador, salvar publica uma versão nova na hora.' : 'Salvar envia uma proposta: um administrador aprova antes de chegar ao agente.'} Nunca coloque senhas, tokens ou chaves: o Fóton recusa.</p>
    <label class="fld" style="max-width:none">Instruções<textarea id="fdi" rows="7">${esc(d.instrucoes)}</textarea></label>
    <label class="fld" style="max-width:none">Regras <span class="note">(uma por linha)</span><textarea id="fdr" rows="5">${esc(d.regras.join('\n'))}</textarea></label>
    <label class="fld" style="max-width:none">Autonomia<select id="fda" class="btn">${['consultar', 'sugerir', 'executar_com_aprovacao'].map(a => `<option ${d.autonomia === a ? 'selected' : ''}>${a}</option>`).join('')}</select></label>
    <label class="fld" style="max-width:none">Skills <span class="note">(JSON: lista de {"nome", "descricao", "conteudo"})</span><textarea id="fds" rows="6">${esc(JSON.stringify(d.skills, null, 2))}</textarea></label>
    ${credEditor(d.credenciais)}
    <label class="fld" style="max-width:none">Observações para o agente <span class="note">(texto livre, entra nas regras depois da regra de ouro)</span><textarea id="fdo" rows="3">${esc(d.observacoes || '')}</textarea></label>
    <label class="fld" style="max-width:none">O que mudou<input id="fdn" placeholder="Ex.: incluí a regra de feriado"></label>
    <p class="erro" id="fderr" role="alert"></p>
    <div class="row"><button class="btn pri" type="submit">${adm ? 'Publicar versão' : 'Enviar proposta'}</button><button class="btn" type="button" id="fdcancel">Cancelar</button></div>
  </form>`);
  credLigar();
  $('#fdcancel').onclick = () => dlg.close();
  $('#fd').onsubmit = async e => {
    e.preventDefault(); $('#fderr').textContent = '';
    let skills;
    try { skills = JSON.parse($('#fds').value || '[]'); } catch (err) { $('#fderr').textContent = 'Skills: JSON inválido.'; return; }
    const definicao = {...d, instrucoes: $('#fdi').value, regras: $('#fdr').value.split('\n').map(s => s.trim()).filter(Boolean), autonomia: $('#fda').value, skills, credenciais: credLer(), observacoes: $('#fdo').value.trim()};
    try { const r = await api(`/agentes/${b.id}/definicao`, json({definicao, nota: $('#fdn').value.trim()})); dlg.close(); toast(r.publicada ? 'Publicada a versão ' + r.versao : 'Proposta enviada para aprovação'); abrirAgente(b.id); }
    catch (err) { $('#fderr').textContent = err.message; }
  };
}
$('#bnovo').onclick = () => formAgente(null);

route();
}
