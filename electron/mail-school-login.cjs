const exported = require('./school-login-scripts.json');
const scripts = exported.scripts;
const MICROSOFT = 'https://login.microsoftonline.com';

const MICROSOFT_EMAIL = `({email, origin, submit}) => {
  if (window.top !== window || location.origin !== origin) return false;
  const visible = node => !!(node && !node.closest('[aria-hidden="true"]') &&
    node.getClientRects().length && getComputedStyle(node).visibility !== 'hidden');
  const inputs = [...document.querySelectorAll('input[name="loginfmt"]')]
    .filter(node => visible(node) && !node.disabled && !node.readOnly && ['text', 'email'].includes(node.type));
  const button = document.getElementById('idSIButton9');
  if (inputs.length !== 1 || !visible(button) || button.disabled || button.type !== 'submit' ||
      [...document.querySelectorAll('input[type="password"]')].some(visible)) return false;
  const input = inputs[0], form = input.form;
  if (!form || button.form !== form) return false;
  const valid = () => {
    const action = new URL(button.getAttribute('formaction') || form.action || location.href, location.href);
    const target = (button.getAttribute('formtarget') || form.target || '_self').toLowerCase();
    const method = (button.getAttribute('formmethod') || form.method).toLowerCase();
    return location.origin === origin && input.isConnected && button.isConnected && input.form === form &&
      button.form === form && visible(input) && visible(button) && !input.disabled && !input.readOnly &&
      !button.disabled && action.origin === origin && !action.username && !action.password &&
      ['_self', '_top'].includes(target) && method === 'post';
  };
  if (!valid()) return false;
  if (!submit) return true;
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, email);
  input.dispatchEvent(new Event('input', {bubbles:true}));
  input.dispatchEvent(new Event('change', {bubbles:true}));
  if (!valid() || input.value !== email) return false;
  button.click();
  return true;
}`;

const MICROSOFT_KMSI = `({email, origin, click}) => {
  if (window.top !== window || location.origin !== origin) return false;
  const visible = node => !!(node && !node.closest('[aria-hidden="true"]') &&
    node.getClientRects().length && getComputedStyle(node).visibility !== 'hidden');
  const text = node => (node.value || node.innerText || '').replace(/\\s+/g, ' ').trim();
  const yes = document.getElementById('idSIButton9');
  const no = document.getElementById('idBtn_Back');
  const checkbox = document.getElementById('KmsiCheckboxField');
  if (![yes, no, checkbox].every(visible) || checkbox.type !== 'checkbox' ||
      !['submit', 'button'].includes(yes.type) || yes.disabled || yes.getAttribute('aria-disabled') === 'true' ||
      !/^(yes|是)$/i.test(text(yes)) || !/^(no|否)$/i.test(text(no))) return false;
  const texts = [...document.querySelectorAll('h1,h2,[role="heading"],div,p,span')]
    .filter(visible).map(text);
  const titles = ['stay signed in?', '保持登录状态?'];
  const descriptions = ['do this to reduce the number of times you are asked to sign in.',
    '这样做可以减少系统要求你进行登录的次数。'];
  if (!texts.some(value => titles.includes(value.toLowerCase())) ||
      !texts.some(value => descriptions.includes(value.toLowerCase())) ||
      !texts.some(value => value.toLowerCase() === email.toLowerCase())) return false;
  if (click) yes.click();
  return true;
}`;

function createSchoolLogin({ email, schoolAuth, onProgress = () => {} }) {
  let closed = false, busy = false, lastMessage = '', otpAfter = 0;
  const attempted = { microsoft: false, kmsi: false, password: false, factor: false, switch: false, otp: false };
  const progress = message => {
    if (!closed && lastMessage !== message) { lastMessage = message; onProgress(message); }
  };
  const samePage = (contents, url) => !closed && !contents.isDestroyed() && contents.getURL() === url;
  const evaluate = (contents, script, data, origin) => contents.mainFrame.executeJavaScript(
    `(() => { if (window.top !== window || location.origin !== ${JSON.stringify(origin)}) return null;
      return (${script})(${JSON.stringify(data)}); })()`);

  async function step(contents) {
    if (closed || busy || contents.isDestroyed()) return;
    const url = contents.getURL();
    const origin = loginOrigin(url);
    if (!origin) return;
    busy = true;
    let material;
    try {
      if (origin === MICROSOFT) {
        if (!attempted.kmsi && await evaluate(contents, MICROSOFT_KMSI, {email, origin, click:false}, origin)) {
          if (!samePage(contents, url)) return;
          attempted.kmsi = true;
          const accepted = await evaluate(contents, MICROSOFT_KMSI, {email, origin, click:true}, origin);
          if (accepted) progress('已选择保持登录状态，正在等待邮箱页面。');
          return;
        }
        if (!attempted.microsoft && await evaluate(contents, MICROSOFT_EMAIL, {email, origin, submit:false}, origin)) {
          if (!samePage(contents, url)) return;
          attempted.microsoft = true;
          const sent = await evaluate(contents, MICROSOFT_EMAIL, {email, origin, submit:true}, origin);
          if (sent) progress('已填写学校邮箱，正在等待学校登录页面。');
        }
        return;
      }
      const status = await schoolAuth.status();
      if (!samePage(contents, url)) return;
      const account = status.account;
      if (!account) { progress('尚未配置学校账号，请本人在学校页面登录。'); return; }
      const options = {account, origin};
      const passwordState = await evaluate(contents, scripts.passwordState, options, origin);
      if (!samePage(contents, url)) return;
      if (passwordState?.kind === 'ready') {
        if (attempted.password) return;
        if (!status.passwordSaved) { progress('没有已保存的学校密码，请本人填写。'); return; }
        material = await schoolAuth.material('password', account, origin);
        if (!samePage(contents, url) || material.account !== account) return;
        attempted.password = true;
        const sent = await evaluate(contents, scripts.passwordSubmit,
          {...options, password:material.password, expected:passwordState}, origin);
        progress(sent ? '已提交已保存的学校密码，正在等待验证。' : '密码未自动提交，请本人查看学校页面。');
        return;
      }
      if (!status.otpAvailable) { progress('当前没有可用的学校验证器，请本人完成验证。'); return; }
      if (!attempted.factor) {
        const selection = await evaluate(contents, scripts.factorState, options, origin);
        if (!samePage(contents, url)) return;
        if (selection?.kind === 'ready') {
          attempted.factor = true;
          const selected = await evaluate(contents, scripts.factorSelect, {...options, expected:selection}, origin);
          if (selected) progress('已选择 Google Authenticator，正在使用 Unitflow 验证器。');
          return;
        }
        if (!attempted.switch && await evaluate(contents, scripts.switchFromPush, {...options, click:false}, origin)) {
          if (!samePage(contents, url)) return;
          attempted.switch = true;
          await evaluate(contents, scripts.switchFromPush, {...options, click:true}, origin);
          progress('正在返回验证方式列表，选择 Unitflow 验证器。');
          return;
        }
      }
      if (attempted.otp || Date.now() < otpAfter) return;
      const form = await evaluate(contents, scripts.otpState, undefined, origin);
      if (!samePage(contents, url)) return;
      if (!form || form.password || form.matches.length !== 1 || !form.identity.length ||
          !form.identity.every(value => value.toLowerCase() === account)) return;
      material = await schoolAuth.material('otp', account, origin);
      if (!samePage(contents, url) || material.account !== account) return;
      if (material.retryAfter || material.validFor < 5) {
        otpAfter = Date.now() + Math.max(1, material.retryAfter || material.validFor) * 1000;
        progress('正在等待新的验证码。');
        return;
      }
      attempted.otp = true;
      // The frame API sorts object keys; the SDK compares this metadata as JSON.
      const expected = {formIndex:form.matches[0].formIndex, field:form.matches[0].field};
      const sent = await evaluate(contents, scripts.otpSubmit,
        {...options, code:material.code, expected}, origin);
      progress(sent ? '已提交 Unitflow 验证码，正在等待邮箱页面。' : '验证码未自动提交，请本人查看学校页面。');
    } catch {
      if (samePage(contents, url)) progress('自动登录暂未完成，请在学校页面查看是否需要本人操作。');
    } finally {
      material = null;
      busy = false;
    }
  }

  return {step, close() { closed = true; }};
}

function loginOrigin(value) {
  try {
    const url = new URL(value);
    return !url.username && !url.password && [MICROSOFT, exported.origin].includes(url.origin) ? url.origin : null;
  } catch { return null; }
}

module.exports = { createSchoolLogin };
