/* Isolated Service Center browser test. No terminal/process or live workspace. */
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const http = require("node:http");
const path = require("node:path");
const puppeteer = require("puppeteer-core");
const base = path.join(__dirname, "../../dashboard");
const markup = /<article class="panel" id="serviceCenter"[\s\S]*?<\/article>/;
const sizes = [[320,568],[360,720],[390,844],[430,860],[768,800],[1024,900],[1440,900],[844,390]];
let allUnavailable = false;
let postCount = 0, managerCount = 0, outcome = "requested", healthy = true, requestedDiscovery = 0;
(async () => {
  assert(process.env.CHROME_BIN);
  const pageHtml = (await fs.readFile(path.join(base, "index.html"), "utf8")).match(markup)?.[0];
  assert(pageHtml);
  const stub = http.createServer(async (req, res) => {
    res.setHeader("Content-Security-Policy", "default-src 'self'; object-src 'none'");
    const reply = (value, code = 200) => { res.writeHead(code, {"Content-Type":"application/json"}); res.end(JSON.stringify(value)); };
    const url = new URL(req.url, "http://127.0.0.1");
    if (url.pathname === "/") {
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      return res.end('<html lang="fa" dir="rtl"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="/service-center.css"><script defer src="/service-center.js"></script><main>' + pageHtml + '<div id="dashboardRestartControls"><button id="restartDashboard">Restart dashboard</button></div><div id="workspaceStopControls"><button id="stopWorkspace">Stop workspace</button></div><p id="dashboardRestartFeedback"></p></main></html>');
    }
    if (url.pathname === "/service-center.js" || url.pathname === "/service-center.css") {
      res.setHeader("Content-Type", url.pathname.endsWith(".js") ? "text/javascript" : "text/css");
      return res.end(await fs.readFile(path.join(base, url.pathname.slice(1))));
    }
    if (allUnavailable && req.method === "GET" && url.pathname.startsWith("/api/")) return reply({},503);
    if (url.pathname === "/api/service/runtime") return reply({restartAvailable:true,stopAvailable:true,
      herdrConsoleAvailable:healthy,serviceManagerAvailable:true,stackMode:healthy?"paperclip-herdr":"paperclip-only"});
    if (url.pathname === "/api/diagnostics") return healthy ? reply({
      paperclip:{online:true}, herdr:{binaryFound:true,sessions:[{running:true}]}
    }) : reply({},503);
    if (url.pathname === "/api/herdr/discovery") {
      requestedDiscovery += Number(url.searchParams.get("refresh") === "1");
      return reply({targets:[]});
    }
    if (url.pathname === "/api/service/open-manager" && req.method === "POST") {
      let input = "";
      for await (const chunk of req) input += chunk;
      assert.deepEqual(JSON.parse(input), {language:"en",confirm:true});
      managerCount++;
      return reply({state:"requested"});
    }
    if (url.pathname === "/api/service/herdr-console" && req.method === "POST") {
      let input = "";
      for await (const chunk of req) input += chunk;
      assert.deepEqual(JSON.parse(input), {confirm:true});
      postCount++;
      return reply({state:outcome});
    }
    return reply({},404);
  });
  await new Promise(resolve => stub.listen(0,"127.0.0.1",resolve));
  let browser;
  try {
    browser = await puppeteer.launch({executablePath:process.env.CHROME_BIN,headless:true});
    const p = await browser.newPage();
    const errors = [];
    p.on("pageerror", error => errors.push(error.message));
    await p.goto("http://127.0.0.1:" + stub.address().port + "/");
    await p.waitForFunction(() => !document.querySelector("[data-sc-open]").disabled);
    assert.match(await p.$eval("[data-sc-summary]", e => e.textContent), /بدون ایجنت/);
    assert(await p.$("#serviceCenter #restartDashboard"));
    assert(await p.$("#serviceCenter #stopWorkspace"));
    p.once("dialog", d => d.dismiss());
    await p.click("[data-sc-open]");
    assert.equal(postCount,0);
    p.once("dialog", d => d.accept());
    await p.click("[data-sc-open]");
    await p.waitForFunction(() => document.querySelector("[data-sc-status]").textContent.includes("ویندوز رسید"));
    assert.equal(postCount,1);
    for (const [language, direction] of [["fa","rtl"],["en","ltr"]]) {
      await p.evaluate(([lang,dir]) => { document.documentElement.lang=lang; document.documentElement.dir=dir; }, [language,direction]);
      for (const [width,height] of sizes) {
        await p.setViewport({width,height});
        assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        assert(await p.$eval("[data-sc-open]",e=>e.getBoundingClientRect().height>=44));
      }
    }
    assert.match(await p.$eval("[data-sc-summary]", e => e.textContent), /Running, no recognized CLI agent/);
    p.once("dialog", d => d.dismiss());
    await p.click("[data-sc-manager]");
    assert.equal(managerCount,0);
    p.once("dialog", d => d.accept());
    await p.click("[data-sc-manager]");
    await p.waitForFunction(() => document.querySelector("[data-sc-status]").textContent.includes("Service Manager requested"));
    assert.equal(managerCount,1);
    healthy=false;
    await p.click("[data-sc-refresh]");
    await p.waitForFunction(() => document.querySelector("[data-sc-status]").textContent.includes("failed"));
    assert.equal(requestedDiscovery,1);
    assert.match(await p.$eval("[data-sc-mode]", e=>e.textContent), /Paperclip only/);
    assert(await p.$eval("[data-sc-open]", e=>e.disabled));
    allUnavailable=true;
    await p.click("[data-sc-refresh]");
    await p.waitForFunction(() => !document.querySelector("[data-sc-refresh]").disabled);
    assert.match(await p.$eval("[data-sc-summary] > div:first-child", e=>e.textContent), /Not verified/i);
    assert(await p.$eval("[data-sc-manager]", e=>e.disabled));
    assert.deepEqual(errors,[]);
    console.log("Service Center browser fixture passed: FA/EN, 8 viewports, cancel and confirmed requests, partial outage.");
  } finally {
    if (browser) await browser.close();
    stub.close();
  }
})().catch(error => { console.error(error); process.exitCode=1; });
