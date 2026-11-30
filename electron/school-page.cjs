const { WebContentsView, ipcMain, session } = require('electron');
const { randomUUID } = require('node:crypto');
const { pathToFileURL } = require('node:url');

const entrance = 'https://edimension.sutd.edu.sg/';
const hosts = new Set(['edimension.sutd.edu.sg', 'ease.sutd.edu.sg']);
const actions = new Set(['open', 'layout', 'state', 'back', 'reload', 'close']);

function schoolHost(address) {
  const url = URL.parse(address);
  return url && url.protocol === 'https:' && !url.port && !url.username && !url.password && hosts.has(url.hostname)
    ? url.hostname : '';
}

function validBounds(value) {
  return value && Object.keys(value).length === 4 && ['x', 'y', 'width', 'height'].every(k =>
    Number.isFinite(value[k]) && Math.abs(value[k]) <= 1_000_000) && value.width >= 0 && value.height >= 0;
}

function registerSchoolPage(owner, mainFile) {
  const mainURL = pathToFileURL(mainFile).href;
  let view = null, rectangle = null, error = '';

  function state() {
    const contents = view?.webContents;
    return { open: !!contents, host: contents ? schoolHost(contents.getURL()) : '',
      loading: !!contents?.isLoadingMainFrame(), canGoBack: !!contents?.navigationHistory.canGoBack(), error };
  }

  function layout() {
    if (!view) return;
    if (!rectangle) { view.setVisible(false); return; }
    const [width, height] = owner.getContentSize();
    const zoom = owner.webContents.getZoomFactor();
    const { x, y } = rectangle;
    const left = Math.max(0, Math.ceil(x * zoom));
    const top = Math.max(0, Math.ceil(y * zoom));
    const right = Math.min(width, Math.floor((x + rectangle.width) * zoom));
    const bottom = Math.min(height, Math.floor((y + rectangle.height) * zoom));
    if (right <= left || bottom <= top) { view.setVisible(false); return; }
    view.setBounds({ x: left, y: top, width: right - left, height: bottom - top });
    view.setVisible(true);
  }

  function open() {
    const partition = session.fromPartition(`unitflow-manual-school-${randomUUID()}`, { cache: false });
    partition.setPermissionRequestHandler((_contents, _permission, reply) => reply(false));
    partition.setPermissionCheckHandler(() => false);
    partition.setDevicePermissionHandler(() => false);
    partition.on('will-download', event => { event.preventDefault(); error = '学校登录窗口不提供文件下载。'; });
    view = new WebContentsView({ webPreferences: { session: partition, sandbox: true, contextIsolation: true,
      nodeIntegration: false, webviewTag: false, devTools: false, disableDialogs: true } });
    const contents = view.webContents;
    const blocked = '学校请求打开当前窗口未支持的地址。可返回上一页，或在浏览器中访问学校官网。';
    const guard = event => {
      if (!schoolHost(event.url) && (event.isMainFrame || !['about:blank', 'about:srcdoc'].includes(event.url))) {
        event.preventDefault();
        if (event.isMainFrame) error = blocked;
      }
    };
    contents.on('will-frame-navigate', guard);
    contents.on('will-redirect', guard);
    contents.setWindowOpenHandler(({ url, postBody }) => {
      if (schoolHost(url) && !postBody) void contents.loadURL(url).catch(() => {});
      else error = '学校请求打开新窗口。请在当前学校页面继续，或在浏览器中访问学校官网。';
      return { action: 'deny' };
    });
    contents.on('did-start-navigation', event => { if (event.isMainFrame && schoolHost(event.url)) error = ''; });
    contents.on('did-fail-load', (_event, code, _description, _url, isMainFrame) => {
      if (isMainFrame && code !== -3) error = '学校页面加载失败。请检查网络后刷新，或使用学校支持的浏览器。';
    });
    contents.on('render-process-gone', () => { error = '学校页面已停止响应。请关闭后重新打开。'; });
    owner.contentView.addChildView(view);
    layout();
    void contents.loadURL(entrance).catch(() => {}); // did-fail-load supplies the message without exposing URL parameters.
  }

  async function close() {
    if (!view) return;
    const { webContents: contents } = view;
    const partition = contents.session;
    if (!owner.isDestroyed()) owner.contentView.removeChildView(view);
    view = null;
    rectangle = null;
    error = '';
    contents.close({ waitForBeforeUnload: false });
    partition.removeAllListeners('will-download');
    await Promise.allSettled([partition.clearData(), partition.clearAuthCache(), partition.closeAllConnections()]);
  }

  ipcMain.handle('school-page', async (event, action, bounds) => {
    if (event.sender !== owner.webContents || event.senderFrame !== owner.webContents.mainFrame ||
        event.senderFrame.url.split('#')[0] !== mainURL) throw new Error('请从 Unitflow 主窗口打开学校网页。');
    if (!actions.has(action)) throw new Error('未知的学校窗口操作。');
    if (action === 'open' || action === 'layout') {
      if (bounds == null && action === 'layout') rectangle = null;
      else if (validBounds(bounds)) rectangle = bounds;
      else throw new Error('学校页面显示区域无效。');
      if (action === 'open' && !view) open(); else layout();
    } else if (action === 'close') await close();
    else if (action === 'back' && view?.webContents.navigationHistory.canGoBack()) view.webContents.navigationHistory.goBack();
    else if (action === 'reload') view?.webContents.reload();
    return state();
  });
  owner.on('resize', layout);
  owner.webContents.on('did-start-navigation', event => { if (event.isMainFrame && !event.isSameDocument) void close(); });
  owner.webContents.on('render-process-gone', () => { void close(); });
  owner.once('closed', () => { void close(); ipcMain.removeHandler('school-page'); });
  return { close };
}

module.exports = { registerSchoolPage };
