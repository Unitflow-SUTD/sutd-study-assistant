(function(root) {
  "use strict";
  const Core = typeof module !== "undefined" && module.exports ? require("./core.js") : root.MailCollectorCore;
  function pane(doc) {
    const value = doc.getElementById("Skip to message-region");
    if (!value) throw new Error("reading_pane_unavailable");
    return value;
  }
  function text(el) { return (el.innerText || el.textContent || "").trim(); }
  function mailbox(doc) {
    const nodes = [...doc.querySelectorAll('[id^="primaryMailboxRoot"]')];
    const values = [...new Set(nodes.flatMap(n => Core.emails(text(n) + " " + (n.getAttribute("aria-label") || ""))))];
    if (values.length !== 1) throw new Error("single_mailbox_required");
    return values[0];
  }
  function messageList(doc) {
    const region = doc.getElementById("Skip to message list-region");
    if (!region) throw new Error("message_list_unavailable");
    return region;
  }
  function folderSelection(doc) {
    const list=doc.getElementById("Skip to message list-region"),reading=doc.getElementById("Skip to message-region");
    const outside=e=>!(list&&list.contains(e))&&!(reading&&reading.contains(e));
    const roots=[...doc.querySelectorAll('[role="navigation"],[role="tree"],[role="treegrid"],[aria-label="Navigation pane"],[aria-label="导航窗格"]')]
      .filter(e=>outside(e)&&!(list&&e.contains(list)));
    const selected=[...doc.querySelectorAll('[aria-selected="true"],[aria-current="page"]')]
      .filter(e=>outside(e)&&(e.getAttribute('role')==='treeitem'||e.getAttribute('role')==='row'&&roots.some(root=>root.contains(e))));
    const isInbox=e=>[e.getAttribute('aria-label'),e.getAttribute('title'),text(e)].filter(Boolean)
      .some(label=>/^(?:Inbox|收件箱)(?:$|\s*(?:selected|已选中|\d|[,，:：()（）·\[\]-]))/i.test(label.replace(/[\u200e\u200f\u202a-\u202e]/g,'').trim()));
    const navigationHidden=[...doc.querySelectorAll('button,[role="button"]')].filter(outside)
      .some(e=>/^(?:Show navigation pane|显示导航窗格|展开导航窗格)$/i.test(e.getAttribute('aria-label')||e.getAttribute('title')||''));
    return {selectedCount:selected.length,inboxSelected:selected.some(isInbox),navigationHidden,
      selectedRoles:[...new Set(selected.map(e=>e.getAttribute('role')))]};
  }
  function assertInbox(doc, url) {
    const parsed = new URL(url), path = parsed.pathname;
    if (parsed.protocol!=="https:" || !Core.HOSTS.has(parsed.hostname) || parsed.port || parsed.username || parsed.password) throw new Error("open_inbox_first");
    messageList(doc);
    // Only folder navigation is evidence of the current folder. Selected message
    // rows, body content and selected controls elsewhere must not influence it.
    const selection=folderSelection(doc),inboxSelected=selection.inboxSelected;
    if (selection.selectedCount&&!inboxSelected) throw new Error("open_inbox_first");
    if (/^\/mail\/(?:\d+\/)?inbox(?:\/|$)/i.test(path)) return;
    // Outlook also uses account-prefixed shell/message routes. Those do not
    // identify a folder by themselves; require an explicitly selected Inbox.
    if (inboxSelected&&/^\/mail\/(?:\d+\/)?(?:id\/[^/]+\/?)?$/.test(path)) return;
    if (/^\/mail\/(?:\d+\/)?(?:id\/[^/]+\/?)?$/.test(path)) throw new Error(selection.navigationHidden?"navigation_pane_hidden":"inbox_selection_unavailable");
    throw new Error("open_inbox_first");
  }
  function diagnostics(doc,url) {
    const selection=folderSelection(doc);let folderError=null,mailboxDetected=false;
    try{assertInbox(doc,url);}catch(error){folderError=error.message;}
    try{mailbox(doc);mailboxDetected=true;}catch(_){}
    const path=new URL(url).pathname;
    return {ok:!folderError&&mailboxDetected,folderError:folderError||(!mailboxDetected?'single_mailbox_required':null),
      route:/^\/mail\/(?:\d+\/)?inbox(?:\/|$)/i.test(path)?'inbox':/^\/mail\/(?:\d+\/)?$/.test(path)?'mail_home':/\/id\//.test(path)?'message':'other',
      mailboxDetected,messageListPresent:!!doc.getElementById("Skip to message list-region"),...selection};
  }
  function capture(doc, url, row, options) {
    const region = pane(doc);
    const bodies = [...region.querySelectorAll('[role="document"]')].filter(e => /Message body|邮件正文|邮件内容/i.test(e.getAttribute("aria-label") || ""));
    if (bodies.length !== 1) throw new Error("show_each_message_separately");
    const body = bodies[0];
    const title = [...region.querySelectorAll('[role="heading"][title]')].find(e => !body.contains(e) && e.title.trim());
    if (!title) throw new Error("message_title_unavailable");
    const outside = [...region.querySelectorAll("*")].filter(e => !body.contains(e) && !e.contains(body));
    const lines = outside.flatMap(e => text(e).split(/\r?\n/));
    const timestamp = Core.pickTimestamp(lines,options.timezone,options.dateOrder);
    const from = outside.find(e => /^From:|^发件人[:：]/i.test(e.getAttribute("aria-label") || ""));
    const senderLabel = from ? from.getAttribute("aria-label").replace(/^From:\s*|^发件人[:：]\s*/i,"") : "";
    if (!senderLabel) throw new Error("sender_label_unavailable");
    const addresses = Core.emails(senderLabel);
    const rawHTML = body.innerHTML;
    if (rawHTML.length > 250000) throw new Error("message_too_large");
    return {subject:title.title.trim(), body_html:rawHTML, sent_at:timestamp,
      source_url:Core.canonicalURL(url), conversation_id:row ? row.getAttribute("data-convid") || "" : "",
      sender_name:senderLabel, sender_email:addresses.length === 1 ? addresses[0] : "",
      has_attachments:!!row && /Has attachments|含附件|有附件/i.test(row.getAttribute("aria-label") || ""),
      body_truncated:false};
  }
  function rows(doc) { return [...messageList(doc).querySelectorAll('[role="option"][data-convid]')]; }
  function grouped(row) { return [...row.querySelectorAll("button,[role=button]")].some(e => /(?:Expand|Collapse) conversation|展开对话|折叠对话/i.test(e.getAttribute("aria-label") || "")); }
  const api = {pane,text,mailbox,messageList,folderSelection,diagnostics,assertInbox,capture,rows,grouped};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.OutlookDOM = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
