const state = { data: null, view: 'home', busy: false, lastSync: 0 };

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => Array.from(document.querySelectorAll(selector));

const SIZE_LABELS = { small: '小件', medium: '中件', large: '大件' };
const EVENT_LABELS = {
  user_registered: '用户登记',
  parcel_created: '包裹创建',
  parcel_status_changed: '状态流转',
  parcel_stored: '入柜完成',
  parcel_picked_up: '取件完成'
};

function showToast(message, isError = false) {
  const toast = $('#toast');
  toast.textContent = message;
  toast.classList.toggle('error', isError);
  toast.classList.add('show');
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => toast.classList.remove('show'), 3200);
}

function fixedSizeForPhone(phone) {
  const normalized = String(phone || '').replace(/\D/g, '');
  const map = (state.data && state.data.package_size_by_phone) || {
    13682479740: 'large',
    18965432107: 'large',
    18623456789: 'small',
    13128726665: 'small'
  };
  return map[normalized] || '';
}

function applyPhoneSizeToForm(phone, announced = false) {
  const size = fixedSizeForPhone(phone);
  $$('.segmented input').forEach((input) => {
    input.checked = input.value === size;
  });
  if (announced && size) showToast(`手机号固定匹配为${SIZE_LABELS[size]}`);
  return size;
}

function switchView(view) {
  state.view = view;
  $$('.view').forEach((el) => el.classList.toggle('active', el.id === `view-${view}`));
  $$('.nav-btn').forEach((el) => el.classList.toggle('active', el.dataset.view === view));
}

async function api(path, payload) {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload || {})
  });
  const data = await res.json();
  if (!data.ok) throw new Error(data.error || '操作失败');
  return data;
}

async function parseOcrText() {
  const text = $('#ocrText').value.trim();
  if (!text) {
    showToast('请先粘贴 OCR 文本', true);
    return;
  }
  const result = await api('/api/parse-waybill', { text });
  const fields = result.fields || {};
  const form = $('#storeForm');
  if (fields.receiver_name) form.elements.receiver_name.value = fields.receiver_name;
  if (fields.receiver_phone) form.elements.receiver_phone.value = fields.receiver_phone;
  if (fields.tracking_no) form.elements.tracking_no.value = fields.tracking_no;
  if (fields.sender_name) form.elements.sender_name.value = fields.sender_name;
  if (fields.receiver_phone) applyPhoneSizeToForm(fields.receiver_phone, true);
  const missing = fields.missing_fields || [];
  showToast(missing.length ? `已解析，请补全：${missing.join('、')}` : '面单解析完成，已自动填表');
}

async function ocrStoreParcel() {
  showToast('正在 OCR 识别并入柜，请保持面单在摄像头画面中');
  const result = await api('/api/ocr-store', withHardwareFlag({}));
  showToast(result.message || 'OCR 存件完成');
  await loadState(true);
  switchView('status');
}

async function facePickupParcel() {
  showToast('正在进行人脸识别，请面向摄像头');
  const result = await api('/api/face-pickup', withHardwareFlag({}));
  showToast(result.message || '人脸取件完成');
  await loadState(true);
  switchView('status');
}

async function loadState(silent = false) {
  try {
    const res = await fetch('/api/state', { cache: 'no-store' });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || '状态接口异常');
    state.data = data;
    state.lastSync = Date.now();
    render();
    setSyncStatus('online', '已同步');
  } catch (err) {
    setSyncStatus('error', '同步失败');
    if (!silent) showToast(`状态同步失败：${err.message}`, true);
  }
}

function setSyncStatus(kind, text) {
  const pill = $('#syncPill');
  pill.textContent = text;
  pill.classList.toggle('online', kind === 'online');
  pill.classList.toggle('error', kind === 'error');
}

function render() {
  if (!state.data) return;
  const { summary } = state.data;
  const occupiedRate = summary.lockers_total
    ? Math.round((summary.lockers_occupied / summary.lockers_total) * 100)
    : 0;

  $('#occupiedCount').textContent = `${summary.lockers_occupied}/${summary.lockers_total}`;
  $('#waitingCount').textContent = summary.waiting;
  $('#exceptionCount').textContent = summary.exceptions;
  $('#userCount').textContent = summary.users;
  $('#statusLine').textContent = summary.waiting > 0
    ? `当前有 ${summary.waiting} 个包裹等待取件，${summary.lockers_occupied} 个柜格占用中。`
    : '系统空闲，柜格状态已同步。';
  $('#occupancyMeter').style.setProperty('--meter', `${occupiedRate}%`);
  $('#occupancyMeter strong').textContent = `${occupiedRate}%`;

  renderWaiting('#waitingList', state.data.waiting_parcels || []);
  renderWaiting('#homeWaitingList', (state.data.waiting_parcels || []).slice(0, 3), true);
  renderRecentParcels();
  renderLockers();
  renderMiniLockers();
  renderSizeBars();
  renderEvents('#eventList', state.data.events || []);
  renderEvents('#sideEventList', state.data.events || []);
  renderUsers();
}

function renderWaiting(selector, parcels, compact = false) {
  const list = $(selector);
  if (!list) return;
  if (!parcels.length) {
    list.innerHTML = '<div class="empty">暂无待取包裹</div>';
    return;
  }
  list.innerHTML = parcels.map((parcel) => `
    <button class="parcel-card" data-pickup-parcel="${escapeAttr(parcel.parcel_id)}">
      <strong>${escapeHtml(parcel.receiver_name || '未命名')}</strong>
      <span>${escapeHtml(maskPhone(parcel.receiver_phone || ''))}</span>
      <span>单号 ${escapeHtml(parcel.tracking_no || '')}</span>
      <div class="pill-row">
        <span class="pill">${escapeHtml(parcel.locker_id || '-')} · ${escapeHtml(parcel.size_label || '')}</span>
        ${compact ? '' : '<span class="pill gray">点击取件开柜</span>'}
      </div>
    </button>
  `).join('');
}

function renderRecentParcels() {
  const box = $('#recentParcelList');
  const parcels = state.data.recent_parcels || [];
  if (!parcels.length) {
    box.innerHTML = '<div class="empty">暂无包裹记录</div>';
    return;
  }
  box.innerHTML = parcels.slice(0, 7).map((parcel) => `
    <article class="recent-card">
      <b>${escapeHtml(parcel.receiver_name || '未命名')} · ${escapeHtml(parcel.status_label || parcel.status || '')}</b>
      <span>${escapeHtml(parcel.locker_id || '-')} / ${escapeHtml(parcel.tracking_no || '')} / ${formatTime(parcel.created_at)}</span>
    </article>
  `).join('');
}

function renderLockers() {
  const grid = $('#lockerGrid');
  const lockers = state.data.lockers || [];
  grid.innerHTML = lockers.map((locker) => `
    <article class="locker-card ${locker.occupied ? 'occupied' : ''}">
      <div>
        <h3>${escapeHtml(locker.locker_id)}</h3>
        <small>${escapeHtml(locker.size_label)} · ${locker.occupied ? '已占用' : '空闲'} · ${locker.door_open ? '门开' : '门关'}</small>
        <p>${locker.parcel ? `${escapeHtml(locker.parcel.receiver_name || '')}<br>${escapeHtml(maskPhone(locker.parcel.receiver_phone || ''))}` : '可分配'}</p>
      </div>
      <button class="open-test" data-open-locker="${escapeAttr(locker.locker_id)}">测试开柜</button>
    </article>
  `).join('');
}

function renderMiniLockers() {
  const grid = $('#miniLockers');
  const lockers = state.data.lockers || [];
  grid.innerHTML = lockers.map((locker) => `
    <div class="mini-locker ${locker.occupied ? 'occupied' : ''}" title="${escapeAttr(locker.locker_id)}">
      ${escapeHtml(locker.locker_id)}
    </div>
  `).join('');
}

function renderSizeBars() {
  const box = $('#sizeBars');
  const stats = state.data.size_stats || {};
  const rows = ['small', 'medium', 'large'].map((size) => {
    const item = stats[size] || { total: 0, occupied: 0 };
    const fill = item.total ? Math.round((item.occupied / item.total) * 100) : 0;
    return `
      <div class="size-bar">
        <span>${SIZE_LABELS[size]}</span>
        <div class="size-bar-track"><div class="size-bar-fill" style="--fill:${fill}%"></div></div>
        <b>${item.occupied}/${item.total}</b>
      </div>
    `;
  });
  box.innerHTML = rows.join('');
}

function renderEvents(selector, events) {
  const box = $(selector);
  if (!box) return;
  if (!events.length) {
    box.innerHTML = '<div class="event"><b>暂无事件</b><span>等待业务动作</span></div>';
    return;
  }
  box.innerHTML = events.map((event) => `
    <div class="event">
      <b>${escapeHtml(EVENT_LABELS[event.event_type] || event.event_type || 'event')} · ${formatTime(event.created_at)}</b>
      <span>${escapeHtml(compactPayload(event.payload))}</span>
    </div>
  `).join('');
}

function renderUsers() {
  const box = $('#userList');
  const users = state.data.users || [];
  if (!users.length) {
    box.innerHTML = '<div class="empty">暂无登记用户</div>';
    return;
  }
  box.innerHTML = users.map((user) => `
    <article class="user-card">
      <b>${escapeHtml(user.name || user.face_id || '未命名')}</b>
      <span>face_id: ${escapeHtml(user.face_id || '-')}</span>
      <span>${escapeHtml(maskPhone(user.phone || '未填写手机号'))}</span>
    </article>
  `).join('');
}

function compactPayload(payload) {
  if (!payload) return '';
  const parts = [];
  if (payload.locker_id) parts.push(payload.locker_id);
  if (payload.parcel_id) parts.push(payload.parcel_id);
  if (payload.tracking_no) parts.push(payload.tracking_no);
  if (payload.face_id) parts.push(`face:${payload.face_id}`);
  if (payload.to) parts.push(payload.to);
  if (payload.reason) parts.push(payload.reason);
  return parts.join(' · ') || JSON.stringify(payload);
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>'"]/g, (char) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;'
  })[char]);
}

function escapeAttr(value) {
  return escapeHtml(value).replace(/`/g, '&#96;');
}

function maskPhone(phone) {
  const value = String(phone || '');
  if (!/^1\d{10}$/.test(value)) return value;
  return `${value.slice(0, 3)}****${value.slice(-4)}`;
}

function formatTime(seconds) {
  if (!seconds) return '--:--';
  const date = new Date(seconds * 1000);
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
}

function formToObject(form) {
  return Object.fromEntries(new FormData(form).entries());
}

function withHardwareFlag(payload) {
  return { ...payload, open_locker: $('#openHardware').checked };
}

async function guarded(action) {
  if (state.busy) return;
  state.busy = true;
  document.body.classList.add('busy');
  try { await action(); }
  finally {
    state.busy = false;
    document.body.classList.remove('busy');
  }
}

function bindEvents() {
  $$('[data-view]').forEach((button) => {
    button.addEventListener('click', () => switchView(button.dataset.view));
  });

  $('#refreshPickup').addEventListener('click', () => loadState());

  $('#parseOcrBtn').addEventListener('click', () => {
    guarded(parseOcrText).catch((err) => showToast(err.message, true));
  });

  $('#consoleOcrStoreBtn').addEventListener('click', () => {
    guarded(ocrStoreParcel).catch((err) => showToast(err.message, true));
  });

  $('#consoleFacePickupBtn').addEventListener('click', () => {
    guarded(facePickupParcel).catch((err) => showToast(err.message, true));
  });

  $('#storeForm').addEventListener('submit', (event) => {
    event.preventDefault();
    guarded(async () => {
      const payload = withHardwareFlag(formToObject(event.currentTarget));
      const fixedSize = applyPhoneSizeToForm(payload.receiver_phone);
      if (!fixedSize) {
        throw new Error('手机号不在固定大小表中：大件 13682479740、18965432107；小件 18623456789、13128726665');
      }
      payload.size = fixedSize;
      payload.raw_ocr_text = $('#ocrText').value.trim() || 'manual_console_ui';
      const result = await api('/api/store', payload);
      showToast(result.message || '存件完成');
      event.currentTarget.reset();
      $('#ocrText').value = '';
      $('#size-small').checked = true;
      await loadState(true);
      switchView('status');
    }).catch((err) => showToast(err.message, true));
  });

  $('#pickupForm').addEventListener('submit', (event) => {
    event.preventDefault();
    guarded(async () => {
      const payload = withHardwareFlag(formToObject(event.currentTarget));
      const result = await api('/api/pickup', payload);
      showToast(result.message || '取件完成');
      event.currentTarget.reset();
      await loadState(true);
      switchView('status');
    }).catch((err) => showToast(err.message, true));
  });

  $('#userForm').addEventListener('submit', (event) => {
    event.preventDefault();
    guarded(async () => {
      const payload = formToObject(event.currentTarget);
      const result = await api('/api/users', payload);
      showToast(result.message || '用户登记完成');
      event.currentTarget.reset();
      await loadState(true);
    }).catch((err) => showToast(err.message, true));
  });

  document.body.addEventListener('click', (event) => {
    const pickup = event.target.closest('[data-pickup-parcel]');
    if (pickup) {
      guarded(async () => {
        const result = await api('/api/pickup', withHardwareFlag({ parcel_id: pickup.dataset.pickupParcel }));
        showToast(result.message || '取件完成');
        await loadState(true);
        switchView('status');
      }).catch((err) => showToast(err.message, true));
      return;
    }

    const open = event.target.closest('[data-open-locker]');
    if (open) {
      guarded(async () => {
        if (!$('#openHardware').checked) {
          showToast('真实开柜动作已关闭，未发送电机指令');
          return;
        }
        const result = await api('/api/open', { locker_id: open.dataset.openLocker });
        showToast(result.message || '已发送开柜动作');
      }).catch((err) => showToast(err.message, true));
    }
  });
}

function tickClock() {
  const now = new Date();
  $('#clock').textContent = now.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
}

bindEvents();
tickClock();
loadState();
setInterval(tickClock, 1000);
setInterval(() => loadState(true), 4000);
