/** 乐器设置。 */
import { api } from '../api/client.js';
import { clear, el } from '../core/dom.js';
import { toast, toastError } from '../core/toast.js';

async function load() {
  const tbody = document.getElementById('instrumentRows');
  tbody.innerHTML = '<tr><td colspan="6"><div class="skeleton"></div></td></tr>';
  try {
    const data = await api.get('/settings/instruments');
    clear(tbody);
    let enabled = 0;
    data.items.forEach((item) => {
      if (item.enabled) enabled += 1;
      const toggle = el('button', {
        class: `btn btn--sm ${item.enabled ? '' : 'btn--danger'}`,
        type: 'button',
        text: item.enabled ? '禁用' : '启用',
      });
      toggle.addEventListener('click', async () => {
        try {
          await api.patch(`/settings/instruments/${item.id}`, { enabled: !item.enabled });
          toast(`${item.name} 已${item.enabled ? '禁用' : '启用'}`, 'success');
          load();
        } catch (error) {
          toastError(error);
        }
      });
      tbody.append(
        el('tr', {}, [
          el('td', {}, [el('strong', { text: item.name }), el('div', { class: 'tiny muted mono', text: item.id })]),
          el('td', { text: item.family_name }),
          el('td', { class: 'small', text: item.engine }),
          el('td', { class: 'small mono', text: `${item.range.low} – ${item.range.high}` }),
          el('td', {}, [
            el('span', { class: `badge ${item.enabled ? '' : 'badge--danger'}`, text: item.enabled ? '启用' : '禁用' }),
          ]),
          el('td', {}, [el('div', { class: 'table__actions' }, [toggle])]),
        ])
      );
    });
    document.getElementById('instrumentMeta').textContent = `${enabled} / ${data.items.length} 件启用`;
  } catch (error) {
    toastError(error);
  }
}

load();
