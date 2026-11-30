(function(root) {
  "use strict";
  const HOSTS = new Set(["outlook.office365.com", "outlook.office.com", "outlook.live.com", "outlook.cloud.microsoft"]);
  const EMAIL = /[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Z0-9.-]+\.[A-Z]{2,}/ig;
  function emails(text) { return [...new Set((text.match(EMAIL) || []).map(s => s.toLowerCase()))]; }
  function canonicalURL(raw) {
    const url = new URL(raw);
    if (url.protocol !== "https:" || !HOSTS.has(url.hostname) || url.port || url.username || url.password ||
        !/^\/mail\/(?:\d+\/)?(?:[^/]+\/)?id\/[^/]+\/?$/.test(url.pathname)) throw new Error("message_link_unavailable");
    return url.origin + url.pathname;
  }
  function partsAt(instant, zone) {
    const parts = new Intl.DateTimeFormat("en-CA", {timeZone: zone, year:"numeric", month:"2-digit",
      day:"2-digit", hour:"2-digit", minute:"2-digit", second:"2-digit", hourCycle:"h23"}).formatToParts(instant);
    return Object.fromEntries(parts.filter(p => p.type !== "literal").map(p => [p.type, Number(p.value)]));
  }
  function parseTimestamp(text, zone, order="DMY") {
    // Full calendar date only. Never guess a year from list labels such as Today/Yesterday.
    const normalized = text.trim().replace(/[\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, "").replace(/\s+/g," ");
    const match = normalized.match(/^(?:(?:Monday|Mon|Tuesday|Tue|Wednesday|Wed|Thursday|Thu|Friday|Fri|Saturday|Sat|Sunday|Sun)[, ]+)?(\d{1,2})[\/.](\d{1,2})[\/.](\d{4})[, ]+(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)?$/i);
    if (!match || !["DMY","MDY"].includes(order)) throw new Error("full_header_timestamp_unavailable");
    const [a,b,year,hour,minute,second] = match.slice(1,7).map(v => Number(v || 0));
    const day = order === "DMY" ? a : b, month = order === "DMY" ? b : a;
    const ampm = (match[7] || "").toUpperCase();
    if (hour > (ampm ? 12 : 23) || (ampm && hour < 1) || minute > 59 || second > 59) throw new Error("invalid_header_timestamp");
    const h = ampm ? hour % 12 + (ampm === "PM" ? 12 : 0) : hour;
    const nominal = Date.UTC(year, month-1, day, h, minute, second);
    const check = new Date(nominal);
    if (month < 1 || month > 12 || day < 1 || check.getUTCMonth() !== month-1 || check.getUTCDate() !== day || year < 2000) throw new Error("invalid_header_timestamp");
    let instant = nominal;
    for (let i=0; i<3; i++) {
      const p = partsAt(new Date(instant), zone);
      const asUTC = Date.UTC(p.year,p.month-1,p.day,p.hour,p.minute,p.second);
      instant = nominal - (asUTC - instant);
    }
    const p = partsAt(new Date(instant), zone);
    if (p.year!==year || p.month!==month || p.day!==day || p.hour!==h || p.minute!==minute) throw new Error("ambiguous_header_timestamp");
    for (const delta of [-3600000,3600000]) {
      const other=partsAt(new Date(instant+delta),zone);
      if (other.year===year && other.month===month && other.day===day && other.hour===h && other.minute===minute) throw new Error("ambiguous_header_timestamp");
    }
    // The server checks that offset and named timezone agree.
    const offset = Math.round((nominal-instant)/60000);
    const pad = n => String(n).padStart(2,"0");
    return `${year}-${pad(month)}-${pad(day)}T${pad(h)}:${pad(minute)}:${pad(second)}${offset<0?"-":"+"}${pad(Math.floor(Math.abs(offset)/60))}:${pad(Math.abs(offset)%60)}`;
  }
  function pickTimestamp(lines, zone, order) {
    const matches = [];
    for (const line of lines) {
      try { matches.push(parseTimestamp(line,zone,order)); } catch (_) { /* Not a full timestamp line. */ }
    }
    const values = [...new Set(matches)];
    if (values.length !== 1) throw new Error("full_header_timestamp_unavailable");
    return values[0];
  }
  function readState(row) {
    const labels=[...row.querySelectorAll("button,[role=button]")].map(e=>e.getAttribute("aria-label") || e.title || "");
    if (/^Unread\b|^未读/.test(row.getAttribute("aria-label") || "") || labels.some(s=>/^(Mark as read|标记为已读)$/i.test(s))) return "unread";
    if (labels.some(s=>/^(Mark as unread|标记为未读)$/i.test(s))) return "read";
    return "unknown";
  }
  function isUnread(row) {return readState(row)==="unread";}
  const api = {HOSTS,emails,canonicalURL,parseTimestamp,pickTimestamp,isUnread,readState};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.MailCollectorCore = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
