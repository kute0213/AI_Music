/** 弹窗与确认框。 */
export function openModal(id) {
  const modal = document.getElementById(id);
  if (!modal) return;
  modal.hidden = false;
  const focusable = modal.querySelector('input, select, textarea, button');
  if (focusable) focusable.focus();
}

export function closeModal(id) {
  const modal = document.getElementById(id);
  if (modal) modal.hidden = true;
}

export function bindModalClose() {
  document.addEventListener('click', (event) => {
    const target = event.target.closest('[data-close]');
    if (target) closeModal(target.dataset.close);
    if (event.target.classList && event.target.classList.contains('modal')) {
      event.target.hidden = true;
    }
  });
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    document.querySelectorAll('.modal:not([hidden])').forEach((modal) => {
      modal.hidden = true;
    });
  });
}

export function confirmDialog(message, { confirmText = '确认', danger = false } = {}) {
  return new Promise((resolve) => {
    const wrapper = document.createElement('div');
    wrapper.className = 'modal';
    wrapper.innerHTML = `
      <div class="modal__panel">
        <div class="modal__head"><span>请确认</span></div>
        <div class="modal__body"><p></p></div>
        <div class="modal__foot">
          <button class="btn" data-act="cancel">取消</button>
          <button class="btn ${danger ? 'btn--danger' : 'btn--primary'}" data-act="ok">${confirmText}</button>
        </div>
      </div>`;
    wrapper.querySelector('p').textContent = message;
    document.body.appendChild(wrapper);
    const finish = (value) => {
      wrapper.remove();
      resolve(value);
    };
    wrapper.addEventListener('click', (event) => {
      const action = event.target.dataset && event.target.dataset.act;
      if (action) finish(action === 'ok');
      else if (event.target === wrapper) finish(false);
    });
  });
}
