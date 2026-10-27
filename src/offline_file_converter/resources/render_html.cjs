// Runs in the bundled Node runtime, never in the user's installed browser.
const fs = require('node:fs');
const { pathToFileURL } = require('node:url');

async function main() {
  const config = JSON.parse(fs.readFileSync(0, 'utf8'));
  const { chromium } = require(config.driver);
  const browser = await chromium.launch({
    executablePath: config.browser,
    headless: true,
    chromiumSandbox: true,
    timeout: 30000,
    args: [
      '--disable-background-networking', '--disable-component-update',
      '--disable-domain-reliability', '--disable-sync', '--no-first-run',
      '--host-resolver-rules=MAP * ~NOTFOUND',
      '--force-webrtc-ip-handling-policy=disable_non_proxied_udp',
    ],
  });
  try {
    const context = await browser.newContext({
      offline: true, serviceWorkers: 'block', acceptDownloads: false,
      viewport: { width: 1280, height: 900 }, colorScheme: 'light',
    });
    await context.route('**/*', route => {
      const url = new URL(route.request().url());
      if (['file:', 'data:', 'blob:', 'about:'].includes(url.protocol)
          && (url.protocol !== 'file:' || !url.hostname || url.hostname === 'localhost')) {
        return route.continue();
      }
      return route.abort('internetdisconnected');
    });
    await context.routeWebSocket(/.*/, socket => socket.close());
    const page = await context.newPage();
    page.setDefaultTimeout(30000);
    // The PDF should use the page's visible styling, including background colors.
    await page.emulateMedia({ media: 'screen' });
    await page.goto(pathToFileURL(config.source).href, { waitUntil: 'load', timeout: 30000 });
    // Let local scripts finish initial rendering before collecting lazy images.
    await page.waitForTimeout(1000);
    await page.evaluate(async () => {
      document.querySelectorAll('img[loading="lazy"]').forEach(image => {
        image.loading = 'eager';
      });
      await Promise.all([
        document.fonts.ready,
        ...Array.from(document.images, image => image.decode().catch(() => {})),
      ]);
    });
    await page.pdf({
      path: config.output, format: 'A4', printBackground: true,
      preferCSSPageSize: true, displayHeaderFooter: false,
      margin: { top: '12mm', right: '12mm', bottom: '12mm', left: '12mm' },
      tagged: true,
    });
    await context.close();
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error.message || String(error));
  process.exitCode = 1;
});
