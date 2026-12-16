const STATUS_LABELS = {
  received: 'Recebida',
  awaiting_quote: 'Em orçamento',
  awaiting_approval: 'Aguardando aprovação',
  in_repair: 'Em reparo',
  completed: 'Concluída',
  cancelled: 'Cancelada',
};

const NEXT_ACTIONS = {
  received: { status: 'awaiting_quote', label: 'Iniciar orçamento' },
  awaiting_quote: { status: 'awaiting_approval', label: 'Registrar orçamento' },
  awaiting_approval: { status: 'in_repair', label: 'Aprovar e iniciar' },
  in_repair: { status: 'completed', label: 'Concluir serviço' },
};

const elements = {
  ordersBody: document.querySelector('#orders-body'),
  resultsCount: document.querySelector('#results-count'),
  search: document.querySelector('#search-input'),
  statusFilter: document.querySelector('#status-filter'),
  modal: document.querySelector('#order-modal'),
  form: document.querySelector('#order-form'),
  formError: document.querySelector('#form-error'),
  submitButton: document.querySelector('#submit-order-button'),
  toast: document.querySelector('#toast'),
  toastMessage: document.querySelector('#toast-message'),
};

let searchTimer;
let orderRequestNumber = 0;
let toastTimer;

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (character) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  })[character]);
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = Array.isArray(body.detail)
      ? body.detail.map((item) => item.msg).join(', ')
      : body.detail || 'Não foi possível concluir a solicitação.';
    throw new Error(message);
  }
  return body;
}

function formatDate(value, includeYear = false) {
  if (!value) return '—';
  const parsed = value.length === 10 ? new Date(`${value}T12:00:00`) : new Date(value);
  if (Number.isNaN(parsed.getTime())) return '—';
  return new Intl.DateTimeFormat('pt-BR', {
    day: '2-digit',
    month: 'short',
    ...(includeYear ? { year: 'numeric' } : {}),
  }).format(parsed).replace('.', '');
}

function isOverdue(order) {
  if (!order.promised_at || ['completed', 'cancelled'].includes(order.status)) return false;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const dueDate = new Date(`${order.promised_at}T00:00:00`);
  return dueDate < today;
}

function initials(name) {
  return String(name || '?')
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0] || '')
    .join('')
    .toLocaleUpperCase('pt-BR');
}

function formatCurrency(cents) {
  if (cents === null || cents === undefined) return '';
  return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(cents / 100);
}

function renderOrder(order, index) {
  const overdue = isOverdue(order);
  const action = NEXT_ACTIONS[order.status];
  const equipment = [order.brand, order.model].filter(Boolean).join(' ');
  const estimate = order.estimate_cents ? `<span>${escapeHtml(formatCurrency(order.estimate_cents))}</span>` : '';
  const promised = order.promised_at
    ? `<div class="date-cell ${overdue ? 'is-overdue' : ''}"><strong>${escapeHtml(formatDate(order.promised_at))}</strong><span>${overdue ? 'Prazo vencido' : 'Entrega prevista'}</span></div>`
    : '<span class="muted-dash">—</span>';
  const actionButton = action
    ? `<button class="action-button" type="button" data-order-action="${escapeHtml(order.id)}">${escapeHtml(action.label)}</button>`
    : '<span class="muted-dash">—</span>';

  return `<tr class="${overdue ? 'row-overdue' : ''}">
    <td><div class="order-main"><span class="order-avatar tone-${index % 4}">${escapeHtml(initials(order.customer_name))}</span><div class="order-id-name"><strong>${escapeHtml(order.code)}</strong><span>${escapeHtml(order.customer_name)}</span></div></div></td>
    <td><div class="equipment-cell"><strong>${escapeHtml(equipment || order.equipment_type)}</strong><span>${escapeHtml(order.equipment_type)}${order.serial_number ? ` · ${escapeHtml(order.serial_number)}` : ''}</span></div></td>
    <td><div class="problem-cell" title="${escapeHtml(order.problem)}"><span>${escapeHtml(order.problem)}</span></div></td>
    <td><div class="date-cell"><strong>${escapeHtml(formatDate(order.opened_at))}</strong><span>Registrada</span></div></td>
    <td>${promised}</td>
    <td><div class="equipment-cell"><span class="status-badge status-${escapeHtml(order.status)}">${escapeHtml(STATUS_LABELS[order.status] || order.status)}</span>${estimate}</div></td>
    <td><div class="row-actions">${actionButton}</div></td>
  </tr>`;
}

function renderEmptyState() {
  return `<tr><td colspan="7" class="empty-cell"><div class="empty-state"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4h10M7 8h10M7 12h6M5 3h14v18H5z" stroke-linecap="round" stroke-linejoin="round"/></svg><strong>Nenhuma ordem encontrada</strong><span>Limpe os filtros ou abra uma nova ordem de serviço.</span></div></td></tr>`;
}

async function loadOrders() {
  const requestNumber = ++orderRequestNumber;
  const params = new URLSearchParams();
  const query = elements.search.value.trim();
  const status = elements.statusFilter.value;
  if (query) params.set('q', query);
  if (status) params.set('status', status);
  elements.ordersBody.innerHTML = '<tr><td colspan="7" class="loading-cell"><span class="spinner"></span> Carregando ordens...</td></tr>';

  try {
    const orders = await requestJson(`/api/orders?${params.toString()}`);
    if (requestNumber !== orderRequestNumber) return;
    elements.ordersBody.innerHTML = orders.length ? orders.map(renderOrder).join('') : renderEmptyState();
    elements.resultsCount.textContent = `${orders.length} ${orders.length === 1 ? 'ordem encontrada' : 'ordens encontradas'}`;
  } catch (error) {
    if (requestNumber !== orderRequestNumber) return;
    elements.ordersBody.innerHTML = `<tr><td colspan="7" class="empty-cell"><div class="empty-state"><strong>Não foi possível carregar as ordens</strong><span>${escapeHtml(error.message)}</span></div></td></tr>`;
    elements.resultsCount.textContent = 'Falha ao carregar';
  }
}

async function loadDashboard() {
  try {
    const data = await requestJson('/api/dashboard');
    const { summary } = data;
    document.querySelector('#metric-open').textContent = summary.open_orders;
    document.querySelector('#metric-approval').textContent = summary.awaiting_approval;
    document.querySelector('#metric-repair').textContent = summary.in_repair;
    document.querySelector('#metric-overdue').textContent = summary.overdue;
    document.querySelector('#nav-open-count').textContent = summary.open_orders;
  } catch (error) {
    showToast(`Painel indisponível: ${error.message}`);
  }
}

async function refresh() {
  await Promise.all([loadDashboard(), loadOrders()]);
}

function showToast(message) {
  elements.toastMessage.textContent = message;
  elements.toast.classList.add('visible');
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => elements.toast.classList.remove('visible'), 3200);
}

function openModal() {
  elements.form.reset();
  elements.formError.hidden = true;
  elements.formError.textContent = '';
  elements.modal.hidden = false;
  document.body.style.overflow = 'hidden';
  window.setTimeout(() => elements.form.elements.customer_name.focus(), 30);
}

function closeModal() {
  elements.modal.hidden = true;
  document.body.style.overflow = '';
}

function estimateToCents(input) {
  const value = input.trim().replace(/\s/g, '');
  const normalized = value.includes(',')
    ? value.replace(/\./g, '').replace(',', '.')
    : value;
  const amount = Number(normalized);
  if (!Number.isFinite(amount) || amount <= 0 || amount > 5_000_000) return null;
  return Math.round(amount * 100);
}

async function advanceOrder(orderId) {
  const current = await requestJson(`/api/orders/${orderId}`);
  const action = NEXT_ACTIONS[current.status];
  if (!action) return;
  let estimateCents;

  if (current.status === 'awaiting_quote') {
    const enteredAmount = window.prompt('Qual é o valor do orçamento? Exemplo: 250,00');
    if (enteredAmount === null) return;
    estimateCents = estimateToCents(enteredAmount);
    if (!estimateCents) {
      showToast('Informe um valor válido para o orçamento.');
      return;
    }
  }

  if (current.status === 'awaiting_approval') {
    const approved = window.confirm(`Confirmar que o cliente aprovou o orçamento de ${formatCurrency(current.estimate_cents)} e iniciar o reparo?`);
    if (!approved) return;
  }

  const payload = { status: action.status };
  if (estimateCents) payload.estimate_cents = estimateCents;
  await requestJson(`/api/orders/${orderId}/status`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
  showToast(action.status === 'completed' ? 'Serviço concluído e registrado.' : 'Ordem atualizada com sucesso.');
  await refresh();
}

document.querySelector('#new-order-button').addEventListener('click', openModal);
document.querySelector('#close-modal-button').addEventListener('click', closeModal);
document.querySelector('#cancel-modal-button').addEventListener('click', closeModal);
document.querySelector('#refresh-button').addEventListener('click', refresh);
document.querySelector('#clear-filters-button').addEventListener('click', () => {
  elements.search.value = '';
  elements.statusFilter.value = '';
  loadOrders();
});

elements.modal.addEventListener('click', (event) => {
  if (event.target === elements.modal) closeModal();
});

document.addEventListener('keydown', (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    elements.search.focus();
  }
  if (event.key === 'Escape' && !elements.modal.hidden) closeModal();
});

elements.search.addEventListener('input', () => {
  window.clearTimeout(searchTimer);
  searchTimer = window.setTimeout(loadOrders, 220);
});
elements.statusFilter.addEventListener('change', loadOrders);

elements.ordersBody.addEventListener('click', async (event) => {
  const button = event.target.closest('[data-order-action]');
  if (!button) return;
  button.disabled = true;
  try {
    await advanceOrder(button.dataset.orderAction);
  } catch (error) {
    showToast(error.message);
    button.disabled = false;
  }
});

elements.form.addEventListener('submit', async (event) => {
  event.preventDefault();
  elements.formError.hidden = true;
  elements.submitButton.disabled = true;
  elements.submitButton.querySelector('span').textContent = 'Salvando...';

  const data = Object.fromEntries(new FormData(elements.form).entries());
  data.serial_number = data.serial_number.trim() || null;
  data.promised_at = data.promised_at || null;

  try {
    const order = await requestJson('/api/orders', {
      method: 'POST',
      body: JSON.stringify(data),
    });
    closeModal();
    elements.search.value = '';
    elements.statusFilter.value = '';
    showToast(`Ordem ${order.code} aberta com sucesso.`);
    await refresh();
  } catch (error) {
    elements.formError.textContent = error.message;
    elements.formError.hidden = false;
  } finally {
    elements.submitButton.disabled = false;
    elements.submitButton.querySelector('span').textContent = 'Abrir ordem';
  }
});

document.querySelector('#today-label').textContent = new Intl.DateTimeFormat('pt-BR', {
  weekday: 'short', day: '2-digit', month: 'short', year: 'numeric',
}).format(new Date()).replace('.', '');

refresh();
