require('./stdio.cjs');
const { app, BrowserWindow, ipcMain, dialog, shell, Tray, Menu } = require('electron');
const { spawn } = require('node:child_process');
const { randomBytes } = require('node:crypto');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const fs = require('node:fs');
const { createMailBrowser } = require('./mail-browser.cjs');
const { openLibraryFile } = require('./library-files.cjs');
const { registerSchoolPage } = require('./school-page.cjs');
const { registerSavedPasswordDisplay } = require('./saved-password-display.cjs');
const { backendPython } = require('./backend-python.cjs');

const root = path.resolve(__dirname, '..');
const mainFile = path.join(root, 'dist', 'index.html');
const mainURL = pathToFileURL(mainFile).href;
const defaultDataRoot = app.isPackaged
  ? path.join(process.env.LOCALAPPDATA || app.getPath('appData'), 'Unitflow')
  : path.join(root, '..', 'data');
const dataRoot = path.resolve(process.env.UNITFLOW_DATA_ROOT || defaultDataRoot);
app.setPath('userData', path.join(dataRoot, '.local', 'electron-user'));
const token = randomBytes(24).toString('hex');
let backend, baseUrl, window, tray, mailBrowser, schoolPage, dismissSavedPassword;
let quitting = false;
let language = 'en';

function updateTrayLabels() {
  if (!tray) return;
  const english = language === 'en';
  tray.setToolTip(english ? 'Unitflow — Study Assistant' : 'Unitflow — 学习助手');
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: english ? 'Open Unitflow' : '打开 Unitflow', click: showWindow },
    { type: 'separator' },
    { label: english ? 'Quit Unitflow' : '退出 Unitflow', click: () => app.quit() },
  ]));
}

function requireMainWindow(event) {
  if (!window || window.isDestroyed() || event.sender !== window.webContents ||
      !event.senderFrame || event.senderFrame !== window.webContents.mainFrame ||
      event.senderFrame.url.split('#')[0] !== mainURL) {
    throw new Error('请从 Unitflow 主窗口操作。');
  }
}

async function main() {
  if (!app.requestSingleInstanceLock()) return app.quit();
  app.on('second-instance', showWindow);
  await app.whenReady();
  try {
    window = new BrowserWindow({
      title: 'Unitflow', width: 1180, height: 800, minWidth: 820, minHeight: 620,
      backgroundColor: '#ffffff', show: false, autoHideMenuBar: true,
      icon: path.join(root, 'assets', 'tray.png'),
      webPreferences: { preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, nodeIntegration: false, sandbox: true },
    });
    await startBackend();
    ipcMain.handle('api', async (event, method, route, body) => {
      requireMainWindow(event);
      const allowed = {
        'GET /api/study/state': true, 'PATCH /api/study/settings': true,
        'POST /api/study/models/refresh': true,
        'POST /api/study/models/test-vision': true,
        'POST /api/study/roots': true, 'POST /api/study/roots/remove': true,
        'POST /api/study/open-source': true, 'PATCH /api/study/embedding-settings': true,
        'POST /api/study/page-preview': true,
        'POST /api/study/index': true, 'GET /api/study/index': true,
        'POST /api/study/start': true, 'POST /api/study/session': true,
        'PATCH /api/study/progress': true, 'POST /api/study/search': true, 'POST /api/study/ask': true,
        'POST /api/study/ask/start': true, 'POST /api/study/ask/status': true,
        'POST /api/study/resume-reading': true,
        'POST /api/study/review/list': true, 'POST /api/study/review/save': true, 'POST /api/study/review/answer': true,
        'GET /api/state': true, 'POST /api/connect': true, 'POST /api/scan': true,
        'POST /api/scan/resume': true,
        'POST /api/cancel': true, 'PATCH /api/settings': true, 'POST /api/disconnect': true,
        'POST /api/onboarding/start': true, 'POST /api/onboarding/confirm': true,
        'POST /api/credentials/forget': true, 'POST /api/school/restore': true,
        'GET /api/mail/state': true, 'POST /api/mail/demo': true,
        'POST /api/mail/connect': true, 'POST /api/mail/disconnect': true,
        'POST /api/mail/sync': true, 'PATCH /api/mail/settings': true,
        'POST /api/mail/todos': true, 'PATCH /api/mail/todos': true,
        'POST /api/mail/todos/delete': true, 'POST /api/mail/review': true,
        'GET /api/assistant/state': true, 'PATCH /api/assistant/settings': true,
        'POST /api/assistant/demo': true, 'POST /api/assistant/analyze': true,
        'GET /api/assistant/materials': true, 'POST /api/assistant/materials/import': true,
      };
      if (!allowed[`${method} ${route}`]) throw new Error('未知操作。');
      return request(method, route, body);
    });
    ipcMain.handle('choose-directory', async event => {
      requireMainWindow(event);
      const result = await dialog.showOpenDialog(window, { properties: ['openDirectory', 'createDirectory'] });
      return result.canceled ? null : result.filePaths[0];
    });
    ipcMain.handle('open-folder', async (event, directory) => {
      requireMainWindow(event);
      if (!path.isAbsolute(directory)) throw new Error('请选择资料保存位置。');
      fs.mkdirSync(directory, { recursive: true });
      const error = await shell.openPath(directory);
      if (error) throw new Error('无法打开该目录，请检查它是否可用。');
    });
    ipcMain.handle('open-file', async (event, relativePath, reveal = false) => {
      requireMainWindow(event);
      const open = file => reveal === true ? shell.showItemInFolder(file) : shell.openPath(file);
      if (typeof relativePath === 'string' && relativePath.startsWith('uf-folder:')) {
        const workspace = await request('GET', '/api/study/state');
        const material = workspace.library.files.find(file => file.relativePath === relativePath);
        const folder = material && workspace.roots.find(item => item.id === material.rootId && item.available);
        if (!folder) throw new Error('这份课件已移出当前资料目录，请重新选择。');
        return openLibraryFile(folder.path, material.sourcePath, open);
      }
      const state = await request('GET', '/api/state');
      await openLibraryFile(state.outputDir, relativePath, open);
    });
    ipcMain.handle('open-external', async (event, address) => {
      requireMainWindow(event);
      const url = new URL(address);
      const hosts = new Set(['outlook.office.com', 'outlook.office365.com', 'outlook.live.com',
        'outlook.cloud.microsoft', 'login.microsoftonline.com', 'microsoft.com', 'www.microsoft.com']);
      if (url.protocol !== 'https:' || !hosts.has(url.hostname) || url.username || url.password) {
        throw new Error('仅支持打开学校邮箱或微软授权页面。');
      }
      await shell.openExternal(url.href);
    });
    window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
    dismissSavedPassword = registerSavedPasswordDisplay(window, requireMainWindow, request);
    schoolPage = registerSchoolPage(window, mainFile);
    mailBrowser = createMailBrowser({ parent: window, root,
      getTitle: () => language === 'en' ? 'Unitflow · Outlook' : 'Unitflow · 内置邮箱',
      importMail: payload => request('POST', '/api/assistant/mail/import', payload), schoolAuth: {
      status: () => request('GET', '/api/mail/browser-auth'),
      material: (kind, account, origin) => request('POST', '/api/mail/browser-auth', { kind, account, origin }),
    } });
    ipcMain.handle('mail-browser', async (event, action, options) => {
      requireMainWindow(event);
      return mailBrowser.run(action, options);
    });
    window.on('close', event => {
      if (!quitting) { event.preventDefault(); window.hide(); }
    });
    ipcMain.on('ui-language', (event, next) => {
      if (event.sender !== window.webContents || event.senderFrame !== window.webContents.mainFrame
          || event.senderFrame.url.split('#')[0] !== mainURL || !['zh-CN', 'en'].includes(next)) return;
      language = next;
      updateTrayLabels();
    });
    await window.loadFile(mainFile);
    window.show();
    tray = new Tray(path.join(root, 'assets', 'tray.png'));
    updateTrayLabels();
    tray.on('click', showWindow);
    tray.on('double-click', showWindow);
  } catch (error) {
    dialog.showErrorBox('Unitflow 无法启动', error.message);
    app.quit();
  }
}

function showWindow() {
  if (window) { window.show(); window.restore(); window.focus(); }
}

async function request(method, route, body) {
  const response = await fetch(baseUrl + route, {
    method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '请检查输入后重试。');
  return result;
}

async function startBackend() {
  const devPython = !app.isPackaged && process.env.UNITFLOW_PYTHON;
  const python = app.isPackaged
    ? path.join(process.resourcesPath, 'python', 'python.exe')
    : devPython || path.join(root, '.venv', 'Scripts', 'python.exe');
  if (!fs.existsSync(python)) throw new Error(app.isPackaged
    ? 'The bundled runtime is missing. Extract the entire Unitflow ZIP and open Unitflow.exe again.'
    : '未找到 Python 运行环境，请先运行 Setup-Unitflow.cmd。');
  const launch = backendPython(python, process.env);
  // A shared Windows dev interpreter can pin another checkout in its python._pth.
  const entry = devPython
    ? ['-c', "import os, runpy, sys\nsys.path.insert(0, os.getcwd())\nrunpy.run_module('backend.server', run_name='__main__', alter_sys=True)"]
    : ['-m', 'backend.server'];
  backend = spawn(launch.executable, ['-B', '-X', 'utf8', ...entry], {
    cwd: root, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'],
    env: { ...launch.env, UNITFLOW_APP_ROOT: dataRoot, UNITFLOW_API_TOKEN: token,
      UNITFLOW_PASSWORD_PARENT: process.platform === 'win32' ? window.getNativeWindowHandle().readBigUInt64LE().toString() : '' },
  });
  const port = await new Promise((resolve, reject) => {
    let output = '';
    const timer = setTimeout(() => reject(new Error('本地服务启动超时，请重新打开 Unitflow。')), 20000);
    backend.once('error', () => { clearTimeout(timer); reject(new Error('无法启动本地服务。')); });
    backend.once('exit', () => {
      clearTimeout(timer);
      reject(new Error(app.isPackaged
        ? 'The local service could not start. Extract the complete ZIP into a new folder and try again.'
        : '本地服务启动失败，请运行 Setup-Unitflow.cmd 检查依赖。'));
    });
    backend.stdout.on('data', chunk => {
      output += chunk.toString();
      const end = output.indexOf('\n');
      if (end >= 0) { clearTimeout(timer); resolve(JSON.parse(output.slice(0, end)).port); }
    });
  });
  baseUrl = `http://127.0.0.1:${port}`;
  for (let attempt = 0; attempt < 50; attempt++) {
    try { await request('GET', '/api/state'); return; }
    catch { await new Promise(resolve => setTimeout(resolve, 100)); }
  }
  throw new Error('本地服务尚未就绪，请重新打开 Unitflow。');
}

app.on('before-quit', event => {
  if (!quitting) {
    event.preventDefault();
    quitting = true;
    dismissSavedPassword?.();
    const stop = Promise.all([
      baseUrl ? request('POST', '/api/shutdown', {}) : Promise.resolve(),
      mailBrowser?.close(),
      schoolPage?.close(),
    ]);
    Promise.race([stop.catch(() => {}), new Promise(resolve => setTimeout(resolve, 20000))]).finally(() => {
      backend?.kill();
      tray?.destroy();
      app.quit();
    });
  }
});
app.on('window-all-closed', () => {});
main();
