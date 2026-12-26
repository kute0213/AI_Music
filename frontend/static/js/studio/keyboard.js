/** 编辑器快捷键。 */
export function bindKeyboard(handlers) {
  document.addEventListener('keydown', (event) => {
    const target = event.target;
    const typing = target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable);
    if (typing) return;
    const mod = event.metaKey || event.ctrlKey;

    if (event.code === 'Space') {
      event.preventDefault();
      handlers.onTogglePlay && handlers.onTogglePlay();
      return;
    }
    if (event.key === 'Enter') {
      handlers.onRewind && handlers.onRewind();
      return;
    }
    if (event.key === 'Delete' || event.key === 'Backspace') {
      if (handlers.onDelete) {
        event.preventDefault();
        handlers.onDelete();
      }
      return;
    }
    if (mod && event.key.toLowerCase() === 'z') {
      event.preventDefault();
      if (event.shiftKey) handlers.onRedo && handlers.onRedo();
      else handlers.onUndo && handlers.onUndo();
      return;
    }
    if (mod && event.key.toLowerCase() === 's') {
      event.preventDefault();
      handlers.onSave && handlers.onSave();
      return;
    }
    if (mod && event.key.toLowerCase() === 'a') {
      event.preventDefault();
      handlers.onSelectAll && handlers.onSelectAll();
      return;
    }
    if (mod && event.key.toLowerCase() === 'c') {
      handlers.onCopy && handlers.onCopy();
      return;
    }
    if (mod && event.key.toLowerCase() === 'v') {
      handlers.onPaste && handlers.onPaste();
      return;
    }
    if (event.key.toLowerCase() === 'q') {
      handlers.onQuantize && handlers.onQuantize();
      return;
    }
    if (event.key.toLowerCase() === 'm') {
      handlers.onMute && handlers.onMute();
      return;
    }
    if (['1', '2', '3', '4'].includes(event.key)) {
      handlers.onSnap && handlers.onSnap(['1', '0.5', '0.25', '0.125'][Number(event.key) - 1]);
      return;
    }
    if (event.key === '+' || event.key === '=') {
      handlers.onZoom && handlers.onZoom(1);
      return;
    }
    if (event.key === '-') {
      handlers.onZoom && handlers.onZoom(-1);
      return;
    }
    if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
      event.preventDefault();
      handlers.onNudge && handlers.onNudge(0, event.key === 'ArrowUp' ? 1 : -1);
      return;
    }
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault();
      handlers.onNudge && handlers.onNudge(event.key === 'ArrowRight' ? 1 : -1, 0);
    }
  });
}
