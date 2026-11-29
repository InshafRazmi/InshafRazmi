// Optional local browser verification. Node 22+ and Chrome; no npm packages.
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdir, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';

const url = process.argv[2];
if (!url) throw new Error('Usage: node scripts/verify_garden_browser.mjs <rendered-README-URL>');
const output = resolve('.garden-qa');
await mkdir(output, { recursive: true });
const chrome = spawn(process.env.CHROME_BIN || 'google-chrome-stable', [
  '--headless', '--disable-gpu', '--no-sandbox', '--disable-background-networking',
  '--disable-extensions', '--allow-file-access-from-files', '--remote-debugging-pipe',
  `--user-data-dir=${output}/chrome-${process.pid}`, 'about:blank',
], { stdio: ['ignore', 'ignore', 'pipe', 'pipe', 'pipe'] });
let sequence = 0;
const pending = new Map();
let buffer = '';
let closing = false;
let chromeErrors = '';
chrome.stderr.on('data', chunk => { chromeErrors = (chromeErrors + chunk.toString()).slice(-5000); });
const rejectPending = reason => {
  if (closing) return;
  for (const task of pending.values()) { clearTimeout(task.timer); task.reject(new Error(`${reason}\n${chromeErrors}`)); }
  pending.clear();
};
chrome.on('error', error => rejectPending(error.message));
chrome.on('exit', code => rejectPending(`Chrome exited (${code})`));
chrome.stdio[3].on('error', error => rejectPending(error.message));
chrome.stdio[4].on('error', error => rejectPending(error.message));
chrome.stdio[4].on('data', chunk => {
  buffer += chunk.toString();
  let end;
  while ((end = buffer.indexOf('\0')) >= 0) {
    const message = JSON.parse(buffer.slice(0, end));
    buffer = buffer.slice(end + 1);
    if (!message.id) continue;
    const task = pending.get(message.id);
    if (!task) continue;
    pending.delete(message.id);
    clearTimeout(task.timer);
    if (message.error) task.reject(new Error(JSON.stringify(message.error)));
    else task.resolve(message.result);
  }
});
const send = (method, params = {}, sessionId) => new Promise((resolve, reject) => {
  const id = ++sequence;
  const timer = setTimeout(() => { pending.delete(id); reject(new Error(`Chrome timed out: ${method}`)); }, 25000);
  pending.set(id, { resolve, reject, timer });
  chrome.stdio[3].write(JSON.stringify({ id, method, params, sessionId }) + '\0');
});
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
const report = [];
try {
  console.log((await send('Browser.getVersion')).product);
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
  const page = (method, params = {}) => send(method, params, sessionId);
  const evaluate = async expression => {
    const response = await page('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (response.exceptionDetails) throw new Error(JSON.stringify(response.exceptionDetails));
    return response.result.value;
  };
  const screenshot = async (name, box) => {
    const params = { format: 'png', captureBeyondViewport: true };
    if (box) params.clip = { ...box, scale: 1 };
    const { data } = await page('Page.captureScreenshot', params);
    const bytes = Buffer.from(data, 'base64');
    await writeFile(`${output}/${name}.png`, bytes);
    return createHash('sha256').update(bytes).digest('hex');
  };
  await page('Page.enable');
  const local = url.startsWith('file:');
  const selector = local ? 'main' : 'article.markdown-body, article, .markdown-body';
  const modes = [
    { name: 'desktop-motion', width: 1280, height: 1000, mobile: false, motion: 'no-preference' },
    { name: 'desktop-static', width: 1280, height: 1000, mobile: false, motion: 'reduce' },
    { name: 'mobile-motion', width: 390, height: 844, mobile: true, motion: 'no-preference' },
    { name: 'mobile-compact', width: 320, height: 844, mobile: true, motion: 'no-preference' },
  ];
  for (const mode of modes.filter(item => !process.env.GARDEN_QA_MODE || item.name === process.env.GARDEN_QA_MODE)) {
    await page('Emulation.setDeviceMetricsOverride', { width: mode.width, height: mode.height, deviceScaleFactor: 1, mobile: mode.mobile });
    await page('Emulation.setUserAgentOverride', { userAgent: mode.mobile
      ? 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Mobile Safari/537.36'
      : 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36' });
    await page('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: mode.motion }, { name: 'prefers-color-scheme', value: 'dark' }] });
    const navigation = await page('Page.navigate', { url });
    if (navigation.errorText) throw new Error(navigation.errorText);
    const until = Date.now() + 20000;
    let ready = false;
    while (Date.now() < until) {
      // GitHub lazily loads README images. Bring the article into view on phones.
      await evaluate(`document.querySelector(${JSON.stringify(selector)})?.scrollIntoView({block:'start'})`);
      ready = await evaluate(`Boolean(document.querySelector(${JSON.stringify(selector)}) && [...document.querySelectorAll('picture img')].length && [...document.querySelectorAll('picture img')].every(img => img.complete && img.naturalWidth > 0))`);
      if (ready) break;
      await wait(300);
    }
    if (!ready) {
      console.error(await evaluate(`JSON.stringify({title:document.title,url:location.href,images:[...document.querySelectorAll('picture img')].map(i=>({src:i.currentSrc,loaded:i.complete,width:i.naturalWidth})),text:document.body.innerText.slice(0,900)})`));
      await screenshot(`${mode.name}-load-failure`);
      throw new Error(`Images did not load in ${mode.name}`);
    }
    await wait(500);
    const details = await evaluate(`(() => {
      const article = document.querySelector(${JSON.stringify(selector)});
      const rect = article.getBoundingClientRect();
      const image = article.querySelector('picture img');
      const box = image.getBoundingClientRect();
      return { viewport: innerWidth, documentWidth: document.documentElement.scrollWidth,
        box: {x: Math.max(0,rect.x+scrollX), y: Math.max(0,rect.y+scrollY), width: rect.width, height: rect.height},
        imageBox: {x: Math.max(0,box.x+scrollX), y: Math.max(0,box.y+scrollY), width: box.width, height: box.height},
        source: image.currentSrc, naturalWidth: image.naturalWidth,
        reducedMotionSources: [...article.querySelectorAll('picture source')].map(s=>s.media),
        links: [...article.querySelectorAll('a')].map(a=>a.href),
        images: [...article.querySelectorAll('picture img')].map(img=>({source:img.currentSrc,loaded:img.complete&&img.naturalWidth>0})),
        text: article.textContent
      };
    })()`);
    if (details.documentWidth > details.viewport) throw new Error(`Horizontal overflow: ${mode.name}: ${details.documentWidth}/${details.viewport}`);
    if (mode.motion === 'reduce' && !details.source.includes('.png')) throw new Error('Static fallback was not selected');
    if (mode.motion !== 'reduce' && !details.source.includes('.gif')) throw new Error('Animated GIF was not selected');
    if (!local) {
      for (const project of ['ArmStrong-Fitness', 'Eco-Share', 'EduVora']) {
        if (!details.links.some(link=>link.includes(`InshafRazmi/${project}`))) throw new Error(`Missing ${project} link`);
      }
      if (!details.text.includes("I'm Inshaf, a full-stack developer")) throw new Error('Missing original bio');
    }
    await screenshot(mode.name, details.box);
    if (mode.motion !== 'reduce') {
      const a = await screenshot(`${mode.name}-frame-a`, details.imageBox);
      await wait(720);
      const b = await screenshot(`${mode.name}-frame-b`, details.imageBox);
      details.animationChangesPixels = a !== b;
      if (a === b) throw new Error(`No browser-visible movement in ${mode.name}`);
    }
    delete details.text;
    delete details.box;
    delete details.imageBox;
    report.push({mode:mode.name,...details});
    await writeFile(`${output}/browser-report.json`, JSON.stringify(report, null, 2) + '\n');
    console.log(`${mode.name}: loaded, fits ${details.viewport}px, ${mode.motion === 'reduce' ? 'PNG fallback' : 'GIF animation verified'}`);
  }
  await writeFile(`${output}/browser-report.json`, JSON.stringify(report, null, 2) + '\n');
} finally {
  closing = true;
  for (const task of pending.values()) clearTimeout(task.timer);
  chrome.kill();
}
