// Consentimento OAuth do Fóton: mostra o pedido do aplicativo e devolve a decisão da pessoa.
{
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pedido = new URLSearchParams(location.search).get('pedido') || '';
const aguardando = new URLSearchParams(location.search).has('aguardando');
const ESCOPOS = {
  'conhecimento:ler': ['Ler a base de conhecimento', 'Buscar e ler rotinas, documentos e aprendizados aprovados dos cofres que você acessa.'],
  'conhecimento:propor': ['Propor aprendizados', 'Enviar aprendizados para revisão, só nas atribuições do seu acesso. Nada entra na base sem aprovação de uma pessoa.'],
};
const tela = id => ['carregando', 'login', 'pedido', 'erro'].forEach(t => { $('#c-' + t).hidden = t !== id; });
const falha = m => { $('#emsg').textContent = m; tela('erro'); };

async function api(caminho, opcoes = {}) {
  const r = await fetch('/api/v1' + caminho, {credentials: 'same-origin', ...opcoes});
  let d = null; try { d = await r.json(); } catch (e) {}
  return {status: r.status, ok: r.ok, d};
}
const json = corpo => ({method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(corpo)});

async function carregar() {
  if (aguardando) { $('#etit').textContent = 'Aplicativo aguardando aprovação'; return falha('Este aplicativo se registrou no Fóton e está aguardando a aprovação de um administrador. O administrador aprova em Conta ▾ > Usuários e acessos > Aplicativos autorizados. Depois disso, volte ao aplicativo e conecte de novo.'); }
  if (!pedido) return falha('O link não traz um pedido de autorização. Volte ao aplicativo e tente conectar de novo.');
  const r = await api('/oauth/pedido?pedido=' + encodeURIComponent(pedido));
  if (r.status === 401) { tela('login'); $('#em').focus(); return; }
  if (!r.ok) return falha(r.d?.erro || 'Erro ' + r.status);
  const p = r.d;
  $('#cli').textContent = p.cliente_nome || p.client_id;
  $('#quem').textContent = `${p.usuario.nome} (${p.usuario.email})`;
  const esc_ = Array.isArray(p.escopos) ? p.escopos : String(p.escopos || '').split(/\s+/).filter(Boolean);
  $('#perm').innerHTML = esc_.map(s => { const [t, d] = ESCOPOS[s] || [s, '']; return `<li><b>${esc(t)}</b>${d ? `<span>${esc(d)}</span>` : ''}</li>`; }).join('');
  const cofres = p.cofres || [];
  const nome = a => a.nome || [nomeCofre(cofres, a.cofre), a.setor, a.atribuicao].filter(Boolean).join(' › ');
  let le, grava;
  if (p.acesso == null) { le = 'todos os cofres'; grava = 'qualquer atribuição'; }
  else {
    le = [...new Set(p.acesso.map(a => nomeCofre(cofres, a.cofre)))].join(', ') || 'nenhum cofre';
    grava = p.acesso.filter(a => a.atribuicao).map(nome).join(', ') || 'nenhuma atribuição (só leitura)';
  }
  $('#acesso').innerHTML = `<p><b>lê:</b> ${esc(le)}; <b>grava em:</b> ${esc(grava)}</p>`;
  $('#cid').textContent = p.client_id;
  $('#dest').textContent = p.redirect_uri || '';
  $('#rec').textContent = p.resource || 'Servidor MCP do Fóton';
  $('#auto').hidden = p.cadastro !== 'automatico';
  tela('pedido'); $('#permitir').focus();
}
const nomeCofre = (cs, c) => cs.find(x => x.cofre === c)?.nome || c;

$('#flogin').onsubmit = async e => {
  e.preventDefault(); $('#lerr').textContent = '';
  const email = $('#em').value.trim(), senha = $('#pw').value;
  if (!email || !senha) { $('#lerr').textContent = 'Preencha e-mail e senha.'; return; }
  $('#entrar').disabled = true;
  const r = await api('/sessao', json({email, senha}));
  $('#entrar').disabled = false; $('#pw').value = '';
  if (!r.ok) { $('#lerr').textContent = r.status === 401 ? 'E-mail ou senha incorretos.' : (r.d?.erro || 'Erro ' + r.status); return; }
  carregar();
};
$('#trocar').onclick = async () => { await api('/sessao', {method: 'DELETE'}); tela('login'); $('#em').focus(); };

async function decidir(aprovar) {
  $('#perr').textContent = '';
  $('#permitir').disabled = $('#negar').disabled = true;
  const r = await api('/oauth/decidir', json({pedido, aprovar}));
  if (r.ok && r.d?.redirect) { location.assign(r.d.redirect); return; }
  $('#permitir').disabled = $('#negar').disabled = false;
  if (r.status === 401) { tela('login'); return; }
  $('#perr').textContent = r.d?.erro || 'Erro ' + r.status;
}
$('#permitir').onclick = () => decidir(true);
$('#negar').onclick = () => decidir(false);

carregar().catch(e => falha(e.message));
}
