const { app, BrowserWindow, session } = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const { createSchoolLogin } = require('./mail-school-login.cjs');

const OUTLOOK = new Set(['outlook.office.com', 'outlook.office365.com', 'outlook.live.com', 'outlook.cloud.microsoft']);
const LOGIN = new Set(['login.microsoftonline.com', 'login.microsoft.com', 'login.live.com',
  'login.windows.net', 'account.live.com', 'ease.sutd.edu.sg']);
const HOME = 'https://outlook.office.com/mail/';

function createMailBrowser({ parent, root, schoolAuth, importMail, getTitle = () => 'Unitflow · 内置邮箱' }) {
  const sources = ['core.js', 'outlook-dom.js'].map(name =>
    fs.readFileSync(path.join(root, 'electron', 'mail-collector', name), 'utf8')).join('\n')
    .replaceAll('doc.getElementById("Skip to message list-region")',
      '(doc.getElementById("Skip to message list-region") || doc.getElementById("跳到邮件列表-region"))')
    .replaceAll('doc.getElementById("Skip to message-region")',
      '(doc.getElementById("Skip to message-region") || doc.getElementById("跳到邮件-region"))')
    .replaceAll('selected|已选中|', 'selected|已选中|已选择|');
  const partition = session.fromPartition('persist:unitflow-outlook');
  partition.setPermissionRequestHandler((_contents, _permission, callback) => callback(false));
  partition.setPermissionCheckHandler(() => false);
  const settingsPath = path.join(app.getPath('userData'), 'mail-browser.json');
  let email = fs.existsSync(settingsPath) ? JSON.parse(fs.readFileSync(settingsPath, 'utf8')).email : null;
  let window = null, timer = null, account = null, inspecting = null, reopening = false, login = null;
  let loadFailed = false;
  let state = { status: 'closed', message: '打开内置邮箱，由本人完成首次登录。',
    email, account: null, sample: null, sessionReused: false };

  function snapshot() { return structuredClone(state); }
  function setStatus(status, message, extra = {}) {
    state = { status, message, email, account, sample: null, sessionReused: false, ...extra };
  }

  async function inspect(capture = false, importing = false) {
    const current = window;
    if (!current || current.isDestroyed() || loadFailed) return snapshot();
    const url = current.webContents.getURL();
    if (!url || url === 'about:blank') return snapshot();
    if (!allowedURL(url, OUTLOOK)) {
      reopening = false;
      if (state.status !== 'login_required') setStatus('login_required', '正在连接学校邮箱。');
      await login?.step(current.webContents);
      return snapshot();
    }
    if (inspecting && !capture) return snapshot();
    const inspection = {};
    inspecting = inspection;
    try {
      const result = await current.webContents.mainFrame.executeJavaScript(`(() => {\n${sources}\n
        const Core = globalThis.MailCollectorCore, DOM = globalThis.OutlookDOM;
        try {
          DOM.assertInbox(document, location.href);
          const account = DOM.mailbox(document);
          if (account !== ${JSON.stringify(email)}) return {account};
          if (!${capture}) return {account};
          const selected = DOM.rows(document).filter(row => row.getAttribute('aria-selected') === 'true');
          if (selected.length !== 1 || Core.readState(selected[0]) !== 'read' || DOM.grouped(selected[0])) {
            return {account, issue: 'select_read_message'};
          }
          const region = DOM.pane(document);
          const bodies = [...region.querySelectorAll('[role="document"]')]
            .filter(node => /Message body|邮件正文|邮件内容/i.test(node.getAttribute('aria-label') || ''));
          if (bodies.length !== 1) return {account, issue: 'show_each_message_separately'};
          const body = bodies[0];
          const outsideBody = node => !body.contains(node) && !node.contains(body);
          const title = [...region.querySelectorAll('[role="heading"][title]')]
            .find(node => !body.contains(node) && node.title.trim());
          if (!title) return {account, issue: 'message_title_unavailable'};
          const from = [...region.querySelectorAll('[aria-label]')].filter(outsideBody)
            .find(node => /^From:|^发件人[:：]/i.test(node.getAttribute('aria-label')));
          if (!from) return {account, issue: 'sender_label_unavailable'};
          const dates = [...region.querySelectorAll('time')].filter(outsideBody);
          const headerTimeText = dates.length === 1
            ? DOM.text(dates[0]) || dates[0].getAttribute('title') || dates[0].getAttribute('datetime') || null : null;
          return {account, bodyText: ${importing} ? DOM.text(body) : undefined, sample: {subject: title.title.trim(),
            sender: from.getAttribute('aria-label').replace(/^From:\\s*|^发件人[:：]\\s*/i, ''),
            headerTimeText, bodyCharacters: DOM.text(body).length}};
        } catch (error) { return {issue: error.message}; }
      })()`);
      if (inspecting !== inspection || window !== current || current.isDestroyed() || current.webContents.getURL() !== url) return snapshot();
      if (result.account && result.account !== email) {
        setStatus('error', '当前登录的邮箱与你填写的不一致，请在内置窗口切换到填写的学校邮箱。');
      } else if (result.issue) {
        const message = result.issue === 'select_read_message'
          ? '请本人打开收件箱中一封已读邮件，再点击验证读取；客户端不会打开未读邮件。'
          : issueMessage(result.issue);
        setStatus(capture ? 'needs_message' : 'login_required', message);
      } else {
        account = result.account;
        const reused = reopening || state.sessionReused;
        if (capture) {
          if (importing) {
            const sourceURL = new URL(url);
            await importMail({ account, subject: result.sample.subject, sender: result.sample.sender,
              bodyText: result.bodyText, sourceUrl: sourceURL.origin + sourceURL.pathname, sentAt: null });
            if (inspecting !== inspection || window !== current || current.isDestroyed()) return snapshot();
          }
          setStatus('read_verified', importing ? '已导入学习助手，可在邮件提炼中查看。' : '已读取当前邮件的标题、发件人与正文长度。',
            { sample: result.sample, sessionReused: reused });
        } else if (!['read_verified', 'needs_message'].includes(state.status) || reopening) {
          setStatus('mailbox_ready', reopening ? '已重新打开同一邮箱，登录会话可复用。' : '学校邮箱已登录，可以验证当前已读邮件。',
            { sessionReused: reused });
        }
        reopening = false;
      }
    } catch {
      if (inspecting === inspection && window === current && !current.isDestroyed() && !current.webContents.isLoading()) {
        setStatus('error', importing ? '当前邮件未能导入学习助手，请重试。' : '当前邮箱页面未能读取，请等页面加载完成后重试。');
      }
    } finally {
      if (inspecting === inspection) inspecting = null;
    }
    return snapshot();
  }

  function openWindow() {
    loadFailed = false;
    setStatus('opening', reopening ? '正在重新打开内置邮箱并检查会话。' : '正在打开邮箱并自动登录学校账号。');
    const current = new BrowserWindow({ parent, title: getTitle(),
      width: 1180, height: 820, minWidth: 820, minHeight: 620, show: false, autoHideMenuBar: true,
      webPreferences: { partition: 'persist:unitflow-outlook', contextIsolation: true,
        nodeIntegration: false, sandbox: true },
    });
    window = current;
    const assistant = createSchoolLogin({ email, schoolAuth, onProgress: message => {
      if (window === current && !current.isDestroyed()) setStatus('login_required', message);
    } });
    login = assistant;
    current.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
    const navigate = (event, url) => {
      if (!allowedURL(url, OUTLOOK) && !allowedURL(url, LOGIN)) {
        event.preventDefault();
        setStatus('error', '内置窗口仅用于 Outlook 和学校登录，请留在邮箱页面。');
      }
    };
    current.webContents.on('will-navigate', navigate);
    current.webContents.on('will-redirect', navigate);
    current.webContents.on('did-start-navigation', event => {
      if (event.isMainFrame && window === current) {
        inspecting = null;
        loadFailed = false;
      }
    });
    current.webContents.on('did-fail-load', (_event, code, _description, _url, isMainFrame) => {
      if (!isMainFrame || code === -3 || window !== current) return;
      loadFailed = true;
      inspecting = null;
      setStatus('error', '邮箱页面未能加载，请检查网络后点击“连接学校邮箱”重试。');
    });
    current.webContents.on('dom-ready', () => { void inspect(); });
    current.webContents.on('did-finish-load', () => { void inspect(); });
    current.webContents.on('did-navigate-in-page', (_event, _url, isMainFrame) => {
      if (isMainFrame) { state.sample = null; setStatus('opening', '正在检查邮箱页面。'); void inspect(); }
    });
    current.once('ready-to-show', () => { if (!parent || parent.isVisible()) current.show(); });
    current.on('closed', () => {
      assistant.close();
      if (window !== current) return;
      inspecting = null;
      clearInterval(timer); timer = null; window = null; login = null;
      setStatus('closed', '邮箱窗口已关闭，登录会话保留在这台电脑。');
    });
    timer = setInterval(() => { void inspect(); }, 1000);
    current.loadURL(HOME).catch(() => {});
  }

  async function run(action, options) {
    if (!['open', 'check', 'import', 'reopen', 'state'].includes(action)) throw new Error('未知邮箱操作。');
    if (action === 'state') return snapshot();
    if (action === 'check') return inspect(true);
    if (action === 'import') return inspect(true, true);
    if (action === 'open') {
      const requestedEmail = normalizeEmail(options?.email || email);
      if (requestedEmail !== email) {
        if (window) window.destroy();
        account = null;
      }
      email = requestedEmail;
      fs.mkdirSync(path.dirname(settingsPath), { recursive: true });
      fs.writeFileSync(settingsPath, JSON.stringify({ email }) + '\n');
    }
    if (action === 'open' && window) {
      window.show(); window.focus();
      if (loadFailed) {
        setStatus('opening', '正在重新加载邮箱页面。');
        // Keep this login assistant's one-attempt limits and the existing session.
        window.loadURL(HOME).catch(() => {});
      }
      return snapshot();
    }
    if (action === 'reopen') {
      if (!account) {
        setStatus('login_required', '请先登录并确认一个学校邮箱，再测试重新打开。');
        return snapshot();
      }
      await partition.cookies.flushStore();
      partition.flushStorageData();
      if (window) window.destroy();
      reopening = true;
    }
    openWindow();
    return snapshot();
  }

  async function close() {
    clearInterval(timer); timer = null;
    if (window) window.destroy();
    await partition.cookies.flushStore();
    partition.flushStorageData();
  }
  return { run, close };
}

function allowedURL(value, hosts) {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && !url.username && !url.password && !url.port && hosts.has(url.hostname);
  } catch { return false; }
}

function normalizeEmail(value) {
  if (typeof value !== 'string') throw new Error('请先填写学校邮箱。');
  const email = value.trim().toLowerCase();
  if (!/^[a-z0-9][a-z0-9._+-]*@(mymail\.)?sutd\.edu\.sg$/.test(email)) {
    throw new Error('请输入完整的 SUTD 学校邮箱。');
  }
  return email;
}

function issueMessage(issue) {
  const messages = {
    single_mailbox_required: '请只打开一个邮箱，并展开左侧邮箱名称。',
    navigation_pane_hidden: '请展开 Outlook 左侧导航，再进入收件箱。',
    inbox_selection_unavailable: '请在 Outlook 左侧明确选择收件箱。',
    open_inbox_first: '请先进入 Outlook 收件箱。',
    message_list_unavailable: '请等待邮箱加载完成，并进入收件箱。',
  };
  return messages[issue] || '请本人打开收件箱中一封已读邮件，并完整展开邮件内容后重试。';
}

module.exports = { createMailBrowser };
