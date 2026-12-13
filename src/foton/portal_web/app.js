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
const TT = {mapa: [null, 'Seu grafo. Sua biblioteca. Um cofre por vez.'], skills: ['Skills', 'Seu cofre no seu agente.'], agentes: ['Agentes', 'Conhecimento com propósito.'], docs: ['Documentação', 'Conecte seu agente ao Fóton.']};

let eu = null, cofre = null, mapa = null;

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
  if (!mapa) await carregarMapa();
  if (h === 'mapa') requestAnimationFrame(() => { size(); if (!fitted) { fit(); fitted = 1; } draw(); });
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
  layout(); sel = null; fitted = 0; $('#info').classList.remove('on');
  tree($('#q').value); titulo(); skills();
  if ($('#p-mapa').classList.contains('on')) { size(); fit(); fitted = 1; }
}

// Fatias radiais: cada atribuição recebe um ângulo proporcional às suas folhas.
function layout() {
  root.x = 0; root.y = 0;
  const ch = p => E.filter(e => e[0] === p).map(e => e[1]);
  const tops = ch(root);
  const groups = [];
  tops.forEach(s => { const atrs = ch(s); if (!atrs.length) groups.push({s, a: null, leaves: [], w: 2}); atrs.forEach(a => groups.push({s, a, leaves: ch(a), w: Math.max(3, ch(a).length) + 1.2})); });
  const tot = groups.reduce((t, g) => t + g.w, 0) + tops.length * 1.5 || 1;
  let ang = -Math.PI / 2;
  tops.forEach(s => {
    ang += .75 * 2 * Math.PI / tot; const a0 = ang;
    groups.filter(g => g.s === s).forEach(g => {
      const span = g.w * 2 * Math.PI / tot, mid = ang + span / 2;
      if (g.a) { g.a.x = Math.cos(mid) * 360; g.a.y = Math.sin(mid) * 360; }
      g.leaves.forEach((l, m) => { const la = ang + span * (m + .5) / g.leaves.length, lr = 470 + (m % 2) * 36; l.x = Math.cos(la) * lr; l.y = Math.sin(la) * lr; });
      ang += span;
    });
    const mid = (a0 + ang) / 2; s.x = Math.cos(mid) * 200; s.y = Math.sin(mid) * 200;
    ang += .75 * 2 * Math.PI / tot;
  });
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
  $$('#tree button').forEach(b => b.onclick = () => { const n = N[+b.dataset.n]; if (location.hash !== '#mapa') location.hash = 'mapa'; select(n, true); });
  hl = f ? new Set(N.filter(m).map(n => n.i)) : null; draw();
}
$('#q').oninput = e => tree(e.target.value);
addEventListener('keydown', e => { if (e.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) && $('#v-app').classList.contains('on')) { e.preventDefault(); $('#q').focus(); } });

/* ---------------- mapa: desenho ---------------- */
const cv = $('#cv'), cx = cv.getContext('2d');
let W = 0, H = 0, dpr = 1, cam = {x: 0, y: 0, k: 1}, sel = null, hov = null, fitted = 0;
function size() { const r = cv.getBoundingClientRect(); dpr = devicePixelRatio || 1; W = r.width; H = r.height; cv.width = W * dpr; cv.height = H * dpr; }
const ro = new ResizeObserver(() => { if (cv.offsetParent) { size(); draw(); } }); ro.observe(cv);
function fit() { if (!N.length || !W) return; let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity; N.forEach(n => { a = Math.min(a, n.x); b = Math.min(b, n.y); c = Math.max(c, n.x); d = Math.max(d, n.y); }); const k = Math.min(W / (c - a + 160), H / (d - b + 200)); cam.k = Math.max(.2, Math.min(1.6, k)); cam.x = -(a + c) / 2; cam.y = -(b + d) / 2 + 20 / cam.k; draw(); }
const toS = (x, y) => [(x + cam.x) * cam.k + W / 2, (y + cam.y) * cam.k + H / 2];
const toW = (x, y) => [(x - W / 2) / cam.k - cam.x, (y - H / 2) / cam.k - cam.y];
function rel(n) { const s = new Set([n.i]); E.forEach(([a, b]) => { if (a === n) s.add(b.i); if (b === n) s.add(a.i); }); if (n.t === 'setor') E.forEach(([a, b]) => { if (a.set === n) s.add(b.i); }); if (n.par) s.add(n.par.i); return s; }
function draw() {
  if (!W) return; cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.clearRect(0, 0, W, H);
  const R = sel ? rel(sel) : null, dim = n => (R && !R.has(n.i)) || (hl && !hl.has(n.i));
  E.forEach(([a, b]) => { const [x1, y1] = toS(a.x, a.y), [x2, y2] = toS(b.x, b.y); const on = R && R.has(a.i) && R.has(b.i); cx.strokeStyle = on ? b.cor : (dim(a) || dim(b)) ? '#ffffff0a' : b.t === 'setor' ? '#ffffff40' : '#ffffff1f'; cx.lineWidth = on ? 1.6 : b.t === 'setor' ? 1.3 : .8; cx.beginPath(); cx.moveTo(x1, y1); cx.lineTo(x2, y2); cx.stroke(); });
  N.forEach(n => { const [x, y] = toS(n.x, n.y); const r = Math.max(1.4, n.r * Math.sqrt(cam.k)); cx.globalAlpha = dim(n) ? .18 : 1;
    if (n.t === 'cofre') { cx.fillStyle = '#FFB21A33'; cx.beginPath(); cx.arc(x, y, r * 1.9, 0, 7); cx.fill(); }
    cx.fillStyle = n.cor; cx.strokeStyle = n.cor; cx.lineWidth = 1.2; cx.beginPath(); cx.arc(x, y, r, 0, 7); n.t === 'apr' ? cx.stroke() : cx.fill();
    if (n === sel || n === hov) { cx.strokeStyle = '#F7F4EC'; cx.lineWidth = 2; cx.beginPath(); cx.arc(x, y, r + 3, 0, 7); cx.stroke(); }
    const showL = n.t === 'cofre' || n.t === 'setor' || (n.t === 'atr' && cam.k > .45) || (n.t !== 'atr' && cam.k > 1.25) || n === hov || n === sel;
    if (showL) { cx.font = `${n.t === 'cofre' ? '600 14px' : n.t === 'setor' ? '600 12.5px' : '500 11.5px'} Inter,sans-serif`; cx.textAlign = 'center'; cx.fillStyle = n.t === 'doc' || n.t === 'apr' ? '#C7CEDA' : '#F7F4EC'; cx.shadowColor = '#0E1117'; cx.shadowBlur = 4; cx.fillText(n.nome, x, y - r - 6); cx.shadowBlur = 0; }
    cx.globalAlpha = 1; });
  $('#zl').textContent = Math.round(cam.k * 100) + '%';
}
function pick(px, py) { let best = null, bd = 1e9; N.forEach(n => { const [x, y] = toS(n.x, n.y); const d = Math.hypot(x - px, y - py), r = Math.max(7, n.r * Math.sqrt(cam.k) + 4); if (d < r && d < bd) { bd = d; best = n; } }); return best; }
let drag = null, moved = 0;
cv.addEventListener('pointerdown', e => { drag = {x: e.clientX, y: e.clientY, cx: cam.x, cy: cam.y}; moved = 0; cv.setPointerCapture(e.pointerId); cv.classList.add('drag'); });
cv.addEventListener('pointermove', e => { const r = cv.getBoundingClientRect(); if (drag) { const dx = e.clientX - drag.x, dy = e.clientY - drag.y; if (Math.abs(dx) + Math.abs(dy) > 3) moved = 1; cam.x = drag.cx + dx / cam.k; cam.y = drag.cy + dy / cam.k; draw(); } else { const h = pick(e.clientX - r.left, e.clientY - r.top); if (h !== hov) { hov = h; cv.style.cursor = h ? 'pointer' : 'grab'; draw(); } } });
cv.addEventListener('pointerup', e => { cv.classList.remove('drag'); const r = cv.getBoundingClientRect(); if (!moved) select(pick(e.clientX - r.left, e.clientY - r.top)); drag = null; });
function zoomAt(f, px = W / 2, py = H / 2) { const [wx, wy] = toW(px, py); cam.k = Math.max(.2, Math.min(4, cam.k * f)); const [nx, ny] = toW(px, py); cam.x += nx - wx; cam.y += ny - wy; draw(); }
cv.addEventListener('wheel', e => { e.preventDefault(); const r = cv.getBoundingClientRect(); zoomAt(Math.exp(-e.deltaY * .0015), e.clientX - r.left, e.clientY - r.top); }, {passive: false});
$('#zi').onclick = () => zoomAt(1.25); $('#zo').onclick = () => zoomAt(.8); $('#fit').onclick = () => { select(null); fit(); };

const TL = {cofre: 'Cofre', setor: 'Setor', atr: 'Atribuição', doc: 'Rotina', apr: 'Aprendizado de bot'};
const DESC = {cofre: 'Nó principal do cofre. Liga todos os setores.', setor: 'Setor do cofre. Equivale a uma squad no modelo.', atr: 'Responsabilidade do setor. Agrupa as rotinas.', doc: 'Documento de rotina escrito pela equipe.', apr: 'Gravado por um bot com gravar_aprendizado. Aguarda revisão de uma pessoa do setor.'};
function select(n, center) {
  sel = n; $$('#tree button').forEach(b => b.classList.toggle('sel', !!n && +b.dataset.n === n.i));
  const box = $('#info'); if (!n) { box.classList.remove('on'); draw(); return; }
  box.classList.add('on'); $('#itp').textContent = TL[n.t]; $('#itp').style.color = n.cor; $('#ih').textContent = n.nome; $('#ip').textContent = DESC[n.t];
  const kids = E.filter(e => e[0] === n).map(e => e[1]), rows = [];
  if (n.t === 'cofre') rows.push(['Setores', kids.length], ['Documentos', docs.length]);
  if (n.t === 'setor') rows.push(['Atribuições', kids.length], ['Documentos', docs.filter(d => d.set === n).length]);
  if (n.t === 'atr') rows.push(['Setor', n.set.nome], ['Rotinas', kids.filter(k => k.t === 'doc').length], ['Pendentes', kids.filter(k => k.t === 'apr').length]);
  if (n.t === 'doc' || n.t === 'apr') { rows.push(['Setor', n.set.nome], ['Atribuição', n.par.nome], ['Status', n.st], ['Atualizado', n.upd]); if (n.autor) rows.push(['Autor', n.autor]); }
  $('#idl').innerHTML = rows.map(([a, b]) => `<dt>${a}</dt><dd>${esc(b)}</dd>`).join('');
  $('#ia').innerHTML = n.id ? '<button class="btn sm" id="iopen">Abrir documento</button>' : '';
  if ($('#iopen')) $('#iopen').onclick = () => abrirDoc(n.id);
  if (center) { const go = () => { cam.x = -n.x; cam.y = -n.y; if (cam.k < .8) cam.k = .9; draw(); }; W ? go() : setTimeout(go, 60); }
  draw();
}
$('#info .x').onclick = () => select(null);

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
  modal('Buscar na base', `<div class="inp" style="margin-bottom:12px"><input id="bq" type="search" placeholder="Pergunte como a um colega: como pago um boleto vencido?"></div><p class="note" style="margin-bottom:10px">A mesma busca que os bots usam: por significado e por palavras, só no cofre ${esc(mapa ? mapa.nome : '')}.</p><div class="res" id="br"></div>`);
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
$('#steps').innerHTML = [['Pegue a skill do cofre', 'Copie o SKILL.md, gerado com os setores atuais do cofre.'], ['Entregue a skill ao agente', 'Cole o conteúdo na conversa ou instale como skill no cliente.'], ['Conecte o MCP', 'Cadastre a URL do servidor no cliente com o token do seu bot.'], ['Confirme o acesso', 'Peça ao agente para chamar estrutura_conhecimento antes de consultar.']].map(([h, p], i) => `<div class="card step"><span class="n">0${i + 1}</span><div><h3>${h}</h3><p>${p}</p></div></div>`).join('');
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
$('#cli').innerHTML = [['Claude.ai, Desktop e Cowork', 'Conector personalizado com a URL do MCP', 'A testar'], ['Claude Code', 'claude mcp add com cabeçalho Authorization', 'A testar'], ['Grok Bot / OpenBot', 'Servidor MCP remoto com token do bot', 'Alvo da proposta'], ['Cursor, Codex e outros', 'Cliente MCP HTTP com cabeçalho', 'Sem roteiro ainda']].map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('');

/* ---------------- agentes (conteúdo fixo; nomes sugeridos) ---------------- */
const AG = [
  ['Documentador', 'Lúmen', 'Entrevista quem faz a rotina e transforma a conversa em documento no modelo, para revisão.', 'Conversa → rotina', `<circle cx="200" cy="150" r="90" fill="#FFB21A" opacity=".08"/><path d="M120 200 L200 180 L280 200 L280 120 L200 100 L120 120Z" fill="#1E2430" stroke="#FFB21A" stroke-width="2"/><path d="M200 100 V180" stroke="#FFB21A" stroke-width="2"/>${[0,1,2,3].map(i => `<line x1="${140+i*8}" y1="${135+i*14}" x2="185" y2="${130+i*12}" stroke="#98A2B3"/><line x1="215" y1="${130+i*12}" x2="${260-i*8}" y2="${135+i*14}" stroke="#98A2B3"/>`).join('')}${[-60,-30,0,30,60].map(a => { const r = a*Math.PI/180; return `<line x1="${200+Math.sin(r)*30}" y1="${95-Math.cos(r)*30}" x2="${200+Math.sin(r)*70}" y2="${95-Math.cos(r)*70}" stroke="#FFB21A" stroke-width="4" stroke-linecap="round"/>`; }).join('')}`],
  ['Atendimento', 'Prisma', 'Responde dúvidas da equipe e dos bots com base nas rotinas, sempre citando a fonte e os limites.', 'Consulta só o cofre atual', `<polygon points="200,70 280,210 120,210" fill="#1E2430" stroke="#3FD0C9" stroke-width="2.5"/><line x1="40" y1="160" x2="170" y2="150" stroke="#F7F4EC" stroke-width="4" stroke-linecap="round"/>${['#FFB21A','#FF8A3D','#F27BA8','#7AA7FF','#3FD0C9','#9BE15D'].map((c, i) => `<line x1="232" y1="${150+i*4}" x2="370" y2="${110+i*20}" stroke="${c}" stroke-width="5" stroke-linecap="round"/>`).join('')}`],
  ['Investigador', 'Zênite', 'Investiga exceções e erros, cruza aprendizados recentes com as rotinas e sugere próximos passos ao setor.', 'Investigação por atribuição', `${[50,90,130].map(r => `<circle cx="200" cy="170" r="${r}" fill="none" stroke="#3FD0C9" stroke-opacity="${.5-r/400}"/>`).join('')}<path d="M200 170 L${200+130*Math.cos(-1)} ${170+130*Math.sin(-1)} A130 130 0 0 1 330 170Z" fill="#3FD0C9" opacity=".15"/>${[[260,110],[150,120],[290,200],[120,220],[230,240]].map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="${i ? 4 : 6}" fill="${i ? '#3FD0C9' : '#FFB21A'}"/>`).join('')}<circle cx="200" cy="170" r="16" fill="#FFB21A"/>`]
];
$('#ags').innerHTML = AG.map(([r, n, d, t, art]) => `<div class="card agc"><svg viewBox="0 0 400 340" role="img" aria-label="Emblema de ${n}"><rect width="400" height="340" fill="#0b0e14"/>${Array.from({length: 40}, (_, i) => `<circle cx="${(i*97)%400}" cy="${(i*53)%340}" r="${i%5 ? .8 : 1.4}" fill="#F7F4EC" opacity=".35"/>`).join('')}${art}</svg><div class="b"><span class="role">${r}</span><h3>${n}</h3><p>${d}</p><span class="tag" style="width:max-content">${t}</span><div class="row"><span class="note">A configurar</span></div></div></div>`).join('');

/* ---------------- docs ---------------- */
$('#dsteps').innerHTML = [['Peça o token do seu bot', 'O administrador gera um token por bot no servidor, com os cofres que ele acessa.'], ['Cadastre o MCP no cliente', 'URL do Fóton e cabeçalho Authorization com o token.'], ['Confira o contexto', 'Comece com estrutura_conhecimento e consulte só o seu cofre.']].map(([h, p], i) => `<div class="card step"><span class="n">0${i + 1}</span><div><h3>${h}</h3><p>${p}</p></div></div>`).join('');
$('#asteps').innerHTML = [['Cadastro', 'O administrador cria o token do bot na VPS (FOTON_TOKENS). Não há cadastro automático.'], ['Configurar', 'O token vai no armazenamento seguro do cliente. Nunca no chat, no Git ou na skill.'], ['Usar', 'O servidor identifica o bot pelo token, limita os cofres e registra quem gravou cada aprendizado.']].map(([h, p], i) => `<div class="card step"><span class="n">0${i + 1}</span><div><h3>${h}</h3><p>${p}</p></div></div>`).join('');
$('#tools').innerHTML = [['estrutura_conhecimento', 'Mostra cofres, setores e atribuições a que o bot tem acesso, com a contagem de documentos.', '(sem argumentos)', 'leitura'], ['buscar_conhecimento', 'Busca híbrida (palavras + significado) nos trechos das rotinas.', 'pergunta, cofre?, setor?, atribuicao?, limite?, incluir_pendentes?', 'leitura'], ['ler_documento', 'Devolve o documento inteiro a partir do documento_id da busca.', 'documento_id', 'leitura'], ['listar_documentos', 'Lista os documentos, por cofre, setor, atribuição e origem.', 'cofre?, setor?, atribuicao?, origem?', 'leitura'], ['gravar_aprendizado', 'Registra exceção, correção ou atalho. Entra como pendente até revisão humana.', 'titulo, conteudo, setor, atribuicao?, cofre?, tags?, fonte?', 'escrita']].map(([n, d, a, k]) => `<div class="card tool"><h3>${n}</h3><p>${d}</p><code>${a}</code><span class="tag ${k === 'escrita' ? 'am' : 'si'}" style="width:max-content">${k}</span></div>`).join('');
$('#campos').innerHTML = [['id', 'Identificador único, ex.: financeiro-contas-a-pagar-diario'], ['cofre', 'Cofre (padrão: administrativo)'], ['setor', 'Setor do cofre (nó do grafo)'], ['atribuicao', 'Atribuição dentro do setor (nó do grafo)'], ['responsavel / substituto', 'Quem executa e quem cobre'], ['frequencia / quando', 'Gatilho da rotina'], ['sistemas', 'ERP, bancos, e-mail'], ['autonomia_do_bot', 'consultar, sugerir ou executar_com_aprovacao'], ['status', 'rascunho, revisado ou validado']].map(r => `<tr><td><code>${r[0]}</code></td><td>${r[1]}</td></tr>`).join('');

/* ---------------- abas internas e utilidades ---------------- */
$$('.sub').forEach(g => g.querySelectorAll('button').forEach(b => b.onclick = () => { g.querySelectorAll('button').forEach(x => x.setAttribute('aria-selected', x === b)); $$(`.dpane[data-g=${g.dataset.g}]`).forEach(p => p.classList.toggle('on', p.dataset.s === b.dataset.s)); }));
$$('[data-copy]').forEach(b => b.onclick = () => copy($(b.dataset.copy).textContent));
$('#sobre').onclick = () => modal('Sobre o Fóton', '<p style="margin-bottom:10px">Fóton é a base de conhecimento dos agentes da SmartSun: rotinas documentadas pela equipe, servidas aos bots por MCP, com aprendizados revisados por pessoas.</p><p class="muted">Hierarquia: cofre › setor › atribuição › rotina.</p>');

route();
}
