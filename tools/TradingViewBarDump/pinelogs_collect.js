// MIT License - Copyright (c) 2025 Quantrosoft Pte. Ltd.
//
// Collects the lines of the 'Bar dump' indicator (bar_dump.pine) out of TradingView's Pine logs panel.
//
// The panel is virtualized: only the few lines near its scroll position are in the page, so a plain select-all misses
// most of them. Paste this whole file into the browser's developer-tools console (F12, Console) while the Pine logs
// panel of the Bar dump indicator is open. The script scrolls the panel from top to bottom in small steps, keeps the
// last text of every chunk number, re-scrolls around chunk numbers it has not seen, and then shows a yellow button at
// the top left of the page: a click downloads pine_logs_bars.txt (one log line per text line, the panel's own
// timestamps included) and copies the same text to the clipboard. Nothing leaves the browser; the script only reads the
// text the panel shows. Progress: the button's caption and window.__barDump (map = chunks collected, end = the
// 'bars-end' line, missing = chunk numbers not found, error = what stopped it).
(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const lineRe = /\]: bars (\d+) ([\s\S]*)$/;
  const endRe = /\]: bars-end chunks=(\d+) bars=(\d+)/;
  const S = (window.__barDump = { map: new Map(), end: null, missing: [], total: 0, done: false, error: null });
  const isLog = e => /\]: bars(-end)? /.test(e.textContent || '');
  const scrollable = n => n && n.scrollHeight > n.clientHeight + 10 && /auto|scroll/.test(getComputedStyle(n).overflowY);
  const button = document.createElement('button');
  button.style.cssText = 'position:fixed;left:40px;top:300px;z-index:2147483647;padding:18px 28px;font-size:20px;' +
    'background:#ffcc00;color:#000;border:2px solid #000;cursor:pointer';
  button.textContent = 'Bar dump: looking for the Pine logs panel';
  document.body.appendChild(button);
  try {
    let seed = [...document.querySelectorAll('span')].find(isLog);
    if (!seed) throw new Error('no Bar dump line is visible - open the Pine logs panel of the Bar dump indicator first');
    let pane = seed.parentElement;
    while (pane && !scrollable(pane)) pane = pane.parentElement;
    if (!pane) throw new Error('no scrollable container around the log lines');
    const collect = () => {
      for (const e of pane.querySelectorAll('span')) {
        const t = e.textContent || '';
        const m = t.match(lineRe);
        if (m) S.map.set(+m[1], t);
        else if (endRe.test(t)) S.end = t;
      }
      S.total = S.end ? +S.end.match(endRe)[1] : 0;
      S.missing = [];
      for (let k = 1; k <= S.total; k++) if (!S.map.has(k)) S.missing.push(k);
      button.textContent = 'Bar dump: ' + S.map.size + ' chunks' + (S.total ? ' of ' + S.total : '') +
        (S.missing.length ? ', ' + S.missing.length + ' missing' : '') + ' ...';
    };
    pane.scrollTop = 0;
    await sleep(400);
    collect();
    let still = 0;
    for (let step = 0; step < 20000; step++) {
      const before = pane.scrollTop;
      pane.scrollTop = before + 350;
      await sleep(90);
      collect();
      if (pane.scrollTop === before) { if (++still >= 5) break; await sleep(300); } else still = 0;
    }
    await sleep(400);
    collect();
    for (let round = 0; round < 3 && S.missing.length; round++) {
      for (const k of [...S.missing]) {
        if (S.map.has(k)) continue;
        const est = Math.round(((k - 1) / S.total) * pane.scrollHeight);
        const span = 6000 + round * 6000;
        for (let pos = Math.max(0, est - span); pos <= est + span && !S.map.has(k); pos += 300) {
          pane.scrollTop = pos;
          await sleep(180);
          collect();
        }
      }
    }
    const keys = [...S.map.keys()].sort((a, b) => a - b);
    const text = keys.map(k => S.map.get(k)).concat(S.end ? [S.end] : []).join('\n') + '\n';
    button.textContent = 'Bar dump: ' + keys.length + ' chunks' + (S.missing.length ? ', ' + S.missing.length + ' MISSING' : '') +
      (S.end ? '' : ', no end line') + ' - click to download and copy';
    button.addEventListener('click', async () => {
      const blob = new Blob([text], { type: 'text/plain' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'pine_logs_bars.txt';
      document.body.appendChild(a);
      a.click();
      a.remove();
      let copied = '';
      try { await navigator.clipboard.writeText(text); copied = ', copied to the clipboard'; } catch (e) { copied = ', clipboard refused: ' + e; }
      button.textContent = 'Bar dump: downloaded ' + blob.size + ' bytes' + copied + ' - click again to repeat';
    });
  } catch (err) {
    S.error = String(err);
    button.textContent = 'Bar dump failed: ' + S.error;
  }
  S.done = true;
})();
