const { ipcMain, screen } = require('electron');

function validBounds(bounds) {
  return bounds && ['x', 'y', 'width', 'height'].every(key =>
    Number.isFinite(bounds[key]) && Math.abs(bounds[key]) <= 1_000_000) && bounds.width >= 0 && bounds.height >= 0;
}

function physicalBounds(owner, rect) {
  if (!rect || owner.isDestroyed() || !owner.isVisible() || owner.isMinimized()) return null;
  const zoom = owner.webContents.getZoomFactor();
  const [width, height] = owner.getContentSize();
  const scale = screen.getDisplayMatching(owner.getBounds()).scaleFactor;
  // A resize can precede React's new layout. Hide the stale rectangle until it fits again.
  if (rect.x < 0 || rect.y < 0 || (rect.x + rect.width) * zoom > width + 1 ||
      (rect.y + rect.height) * zoom > height + 1) return null;
  const left = Math.ceil(Math.max(0, rect.x * zoom) * scale);
  const top = Math.ceil(Math.max(0, rect.y * zoom) * scale);
  const right = Math.floor(Math.min(width, (rect.x + rect.width) * zoom) * scale);
  const bottom = Math.floor(Math.min(height, (rect.y + rect.height) * zoom) * scale);
  return right > left && bottom > top ? { x: left, y: top, width: right - left, height: bottom - top } : null;
}

function registerSavedPasswordDisplay(owner, requireOwner, request) {
  const contents = owner.webContents;
  const displayRoute = '/api/credentials/display';
  let visibility = 'hidden';
  let revision = 0;
  let writes = Promise.resolve();

  async function writeNative(placement) {
    const result = await request('POST', displayRoute, placement);
    if (typeof result?.visible !== 'boolean' || (!placement && result.visible)) {
      throw new Error('密码显示状态未确认。');
    }
    return result.visible;
  }

  function update(body) {
    if (!body && visibility === 'hiding') return writes;
    const current = ++revision;
    visibility = body ? 'possibly-visible' : 'hiding';
    // A blur or close can arrive while the native show is still being processed.
    writes = writes.catch(() => {}).then(async () => {
      if (body && current !== revision) return { visible: false };
      const placement = body && !owner.isDestroyed() && owner.isFocused() ? body : null;
      // If the reply was lost, one hide also clears a show that may already have succeeded.
      const visible = await writeNative(placement).catch(() => writeNative(null));
      if (current !== revision) return { visible: false };
      visibility = visible ? 'possibly-visible' : 'hidden';
      return { visible };
    }).catch(() => {
      if (current === revision) visibility = 'possibly-visible';
      throw new Error('无法更新已保存密码的显示。');
    });
    return writes;
  }

  function dismiss() {
    if (visibility !== 'possibly-visible') return;
    void update(null).catch(() => {});
    if (!contents.isDestroyed() && !contents.isCrashed()) contents.send('saved-password-hidden');
  }

  ipcMain.handle('saved-password-display', (event, action, account, bounds) => {
    requireOwner(event);
    if (action === 'hide') return update(null);
    if (action !== 'show') throw new Error('未知的密码显示操作。');
    if (typeof account !== 'string' || !account.trim() || !validBounds(bounds)) {
      throw new Error('账号或密码显示区域无效。');
    }
    const rectangle = owner.isFocused() ? physicalBounds(owner, bounds) : null;
    return update(rectangle ? { account, ...rectangle } : null);
  });
  for (const event of ['blur', 'hide', 'minimize', 'move', 'resize', 'close']) owner.on(event, dismiss);
  screen.on('display-metrics-changed', dismiss);
  contents.on('did-start-navigation', event => { if (event.isMainFrame) dismiss(); });
  contents.on('render-process-gone', dismiss);
  owner.once('closed', () => {
    dismiss();
    screen.removeListener('display-metrics-changed', dismiss);
    ipcMain.removeHandler('saved-password-display');
  });
  return dismiss;
}

module.exports = { registerSavedPasswordDisplay };
