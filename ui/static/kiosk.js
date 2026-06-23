const app = {
  screen: 'home',
  data: null,
  busy: false,
  inputs: { pickupPhone: '', storePhone: '', tracking: '' },
  store: { receiverName: '', receiverPhone: '', size: 'small' },
  modalAction: null
};

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => Array.from(document.querySelectorAll(selector));

const titles = {
  home: '智能快递柜',
  'pickup-phone': '手机号取件',
  'store-user': '选择取件人',
  'store-phone': '手动手机号',
  'store-size': '选择包裹大小',
  'store-tracking': '输入快递单号',
  status: '柜格状态',
  result: '操作结果'
};

const sizeLabels = { small: '小件', medium: '中件', large: '大件' };

function fixedSizeForPhone(phone) {
  const normalized = String(phone || '').replace(/\D/g, '');
  const map = (app.data && app.data.package_size_by_phone) || {
    13682479740: 'large',
    18965432107: 'large',
    18623456789: 'small',
    13128726665: 'small'
  };
  return map[normalized] || '';
}

function go(screen) {
  app.screen = screen;
  $$('.screen').forEach((el) => el.classList.toggle('active', el.id === `screen-${screen}`));
  $('#screenTitle').textContent = titles[screen] || '智能快递柜';
  $('#backBtn').classList.toggle('hidden', screen === 'home');
  if (screen === 'store-user') renderUsers();
  if (screen === 'store-size') renderStoreHint();
  if (screen === 'status') renderLockers();
}

async function loadState(silent = false) {
  try {
    const res = await fetch('/api/state', { cache: 'no-store' });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || '状态同步失败');
    app.data = data;
    $('#statusDot').textContent = '已同步';
    $('#statusDot').className = 'status-dot ok';
    renderSummary();
    if (app.screen === 'store-user') renderUsers();
    if (app.screen === 'status') renderLockers();
  } catch (err) {
    $('#statusDot').textContent = '失败';
    $('#statusDot').className = 'status-dot err';
    if (!silent) toast(err.message, true);
  }
}

function renderSummary() {
  if (!app.data) return;
  const s = app.data.summary;
  $('#summaryWaiting').textContent = s.waiting;
  $('#summaryOccupied').textContent = `${s.lockers_occupied}/${s.lockers_total}`;
  $('#summaryFree').textContent = Math.max(0, s.lockers_total - s.lockers_occupied);
}

function renderUsers() {
  const box = $('#userPicker');
  const users = (app.data && app.data.users) || [];
  if (!users.length) {
    box.innerHTML = '<div class="hint-card">暂无登记用户，请先在大屏控制台或主程序中登记用户。</div>';
    return;
  }
  box.innerHTML = users.map((user) => `
    <button class="user-card" data-user-phone="${escapeAttr(user.phone || '')}" data-user-name="${escapeAttr(user.name || user.face_id || '')}">
      <b>${escapeHtml(user.name || user.face_id || '未命名')}</b>
      <span>${escapeHtml(maskPhone(user.phone || '未填写手机号'))}</span>
      <span>face_id: ${escapeHtml(user.face_id || '-')}</span>
    </button>
  `).join('');
}

function renderStoreHint() {
  const name = app.store.receiverName || '手动用户';
  const phone = maskPhone(app.store.receiverPhone || '');
  $('#storeReceiverHint').textContent = `取件人：${name} ${phone ? ` / ${phone}` : ''}`;
  $$('.size-picker button').forEach((btn) => btn.classList.toggle('selected', btn.dataset.size === app.store.size));
}

function renderLockers() {
  const box = $('#lockerMap');
  const lockers = (app.data && app.data.lockers) || [];
  box.innerHTML = lockers.map((locker) => `
    <button class="locker-card ${locker.occupied ? 'occupied' : ''}" data-locker="${escapeAttr(locker.locker_id)}">
      <b>${escapeHtml(locker.locker_id)}</b>
      <span>${escapeHtml(locker.size_label)} · ${locker.occupied ? '已占用' : '空闲'}</span>
      <span>${locker.parcel ? escapeHtml(locker.parcel.receiver_name || '') : '可分配'}</span>
    </button>
  `).join('');
}

function buildKeypads() {
  const numberKeys = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '清空', '0', '删除'];
  $$('[data-keypad]').forEach((pad) => {
    const target = pad.dataset.keypad;
    pad.innerHTML = numberKeys.map((key) => {
      const cls = key === '清空' ? 'danger' : key === '删除' ? 'action' : '';
      return `<button type="button" class="${cls}" data-key="${key}" data-target="${target}">${key}</button>`;
    }).join('');
  });
}

function updateDisplays() {
  $('#pickupPhoneDisplay').textContent = app.inputs.pickupPhone || '点击数字键输入';
  $('#storePhoneDisplay').textContent = app.inputs.storePhone || '点击数字键输入';
  $('#trackingDisplay').textContent = app.inputs.tracking || '输入单号';
}

function pressKey(target, key) {
  if (!(target in app.inputs)) return;
  if (key === '清空') app.inputs[target] = '';
  else if (key === '删除') app.inputs[target] = app.inputs[target].slice(0, -1);
  else {
    const max = target === 'tracking' ? 24 : 11;
    if (app.inputs[target].length < max) app.inputs[target] += key;
  }
  updateDisplays();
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

async function guarded(fn) {
  if (app.busy) return;
  app.busy = true;
  try { await fn(); }
  catch (err) { toast(err.message, true); }
  finally { app.busy = false; }
}

function validatePhone(phone) {
  return /^1[3-9]\d{9}$/.test(phone);
}

function validateTracking(value) {
  return /^[A-Z0-9][A-Z0-9-]{7,23}$/.test(value);
}

async function pickupByPhone() {
  const phone = app.inputs.pickupPhone;
  if (!validatePhone(phone)) {
    toast('请输入 11 位有效手机号', true);
    return;
  }
  const result = await api('/api/pickup', { phone, open_locker: true });
  app.inputs.pickupPhone = '';
  updateDisplays();
  await loadState(true);
  showResult('取件完成', result.message || '柜门已打开，请取走包裹后关闭柜门。');
}

async function pickupByFace() {
  toast('正在进行人脸识别，请面向摄像头');
  const result = await api('/api/face-pickup', { open_locker: true });
  await loadState(true);
  showResult('取件完成', result.message || '识别成功，柜门已打开');
}

async function storeParcel() {
  const trackingNo = app.inputs.tracking.toUpperCase();
  if (!app.store.receiverPhone || !validatePhone(app.store.receiverPhone)) {
    toast('取件人手机号不正确', true);
    return;
  }
  const fixedSize = fixedSizeForPhone(app.store.receiverPhone);
  if (!fixedSize) {
    toast('手机号不在固定大小表中', true);
    return;
  }
  if (!validateTracking(trackingNo)) {
    toast('快递单号至少 8 位，可用数字和大写字母', true);
    return;
  }
  const result = await api('/api/store', {
    receiver_name: app.store.receiverName || '触控用户',
    receiver_phone: app.store.receiverPhone,
    tracking_no: trackingNo,
    size: fixedSize,
    sender_name: 'kiosk_touch',
    open_locker: true
  });
  app.inputs.tracking = '';
  updateDisplays();
  await loadState(true);
  showResult('存件完成', `${result.message || '已分配柜格'}。请放入包裹后关闭柜门。`);
}

async function ocrStoreParcel() {
  toast('正在 OCR 识别并入柜，请保持面单在摄像头画面中');
  const result = await api('/api/ocr-store', { open_locker: true });
  await loadState(true);
  showResult('存件完成', result.message || 'OCR 识别完成，已开始入柜动作');
}

async function resetDemoState() {
  const result = await api('/api/reset-state', { source: 'kiosk' });
  await loadState(true);
  toast(result.message || '已清空演示状态');
  go('home');
}

function showResult(title, text) {
  $('#resultCard b').textContent = title;
  $('#resultText').textContent = text;
  go('result');
}

function toast(message, isError = false) {
  const box = $('#toast');
  box.textContent = message;
  box.classList.toggle('err', isError);
  box.classList.add('show');
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => box.classList.remove('show'), 2600);
}

function confirmModal(title, text, action) {
  $('#modalTitle').textContent = title;
  $('#modalText').textContent = text;
  $('#modal').classList.remove('hidden');
  app.modalAction = action;
}

function closeModal() {
  $('#modal').classList.add('hidden');
  app.modalAction = null;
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

function bindEvents() {
  document.body.addEventListener('click', (event) => {
    const goButton = event.target.closest('[data-go]');
    if (goButton) {
      go(goButton.dataset.go);
      return;
    }

    const key = event.target.closest('[data-key]');
    if (key) {
      pressKey(key.dataset.target, key.dataset.key);
      return;
    }

    const prefix = event.target.closest('[data-prefix]');
    if (prefix) {
      app.inputs.tracking = (prefix.dataset.prefix + app.inputs.tracking).slice(0, 24);
      updateDisplays();
      return;
    }

    const user = event.target.closest('[data-user-phone]');
    if (user) {
      if (!validatePhone(user.dataset.userPhone || '')) {
        toast('该用户未登记有效手机号，请手动输入', true);
        return;
      }
      app.store.receiverName = user.dataset.userName || '触控用户';
      app.store.receiverPhone = user.dataset.userPhone;
      go('store-tracking');
      return;
    }

    const size = event.target.closest('[data-size]');
    if (size) {
      app.store.size = size.dataset.size;
      renderStoreHint();
      return;
    }

    const locker = event.target.closest('[data-locker]');
    if (locker) {
      const lockerId = locker.dataset.locker;
      confirmModal('测试开柜', `确认打开 ${lockerId} 吗？这会触发真实硬件动作。`, async () => {
        await api('/api/open', { locker_id: lockerId });
        await loadState(true);
        toast(`已发送打开 ${lockerId}`);
      });
    }
  });

  $('#backBtn').addEventListener('click', () => {
    if (app.screen.startsWith('store-')) go('home');
    else go('home');
  });

  $('#manualUserBtn').addEventListener('click', () => {
    app.store.receiverName = '触控用户';
    app.store.receiverPhone = '';
    app.inputs.storePhone = '';
    updateDisplays();
    go('store-phone');
  });

  $('#storePhoneNext').addEventListener('click', () => {
    if (!validatePhone(app.inputs.storePhone)) {
      toast('请输入 11 位有效手机号', true);
      return;
    }
    app.store.receiverName = '触控用户';
    app.store.receiverPhone = app.inputs.storePhone;
    go('store-tracking');
  });

  $('#pickupConfirm').addEventListener('click', () => guarded(pickupByPhone));
  $('#facePickupBtn').addEventListener('click', () => guarded(pickupByFace));
  $('#storeConfirm').addEventListener('click', () => guarded(storeParcel));
  $('#ocrStoreBtn').addEventListener('click', () => guarded(ocrStoreParcel));
  $('#resetDemoBtn').addEventListener('click', () => {
    confirmModal('清空演示状态', '确认清空所有包裹记录和柜格占用吗？用户信息会保留。', resetDemoState);
  });

  $('#modalCancel').addEventListener('click', closeModal);
  $('#modalOk').addEventListener('click', () => guarded(async () => {
    const action = app.modalAction;
    closeModal();
    if (action) await action();
  }));
}

buildKeypads();
bindEvents();
updateDisplays();
loadState();
setInterval(() => loadState(true), 5000);
