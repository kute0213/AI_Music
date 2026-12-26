/** 轻提示。 */
let stack = null;

function ensureStack() {
  if (!stack || !stack.isConnected) stack = document.getElementById('toastStack');
  if (!stack) {
    stack = document.createElement('div');
    stack.className = 'toast-stack';
    stack.id = 'toastStack';
    document.body.appendChild(stack);
  }
  return stack;
}

export function toast(message, type = 'info', duration = 2800) {
  const host = ensureStack();
  const node = document.createElement('div');
  node.className = `toast${type === 'error' ? ' toast--error' : type === 'success' ? ' toast--success' : ''}`;
  node.textContent = message;
  host.appendChild(node);
  setTimeout(() => {
    node.remove();
  }, duration);
}

export function toastError(error) {
  const message = error && error.message ? error.message : '操作失败';
  toast(message, 'error', 3600);
}
