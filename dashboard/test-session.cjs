// Test en lecture seule. Définir DASHBOARD_URL, avec Playwright disponible pour Node.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");

(async () => {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL });
  try {
    const context = await browser.newContext({storageState:process.env.CT_BROWSER_STATE});
    const url = new URL(process.env.DASHBOARD_URL).origin;
    let delay = false;
    await context.route("**/*", async route => {
      const req = route.request(), target = new URL(req.url());
      if (target.origin !== url || req.method() !== "GET") return route.abort();
      if (["/static/app.js", "/static/app.css"].includes(target.pathname) && process.env.LOCAL_BUNDLE)
        return route.fulfill({ path: path.join(__dirname, "../cryptrading", target.pathname) });
      if (target.searchParams.get("key") === "missing/croisement")
        return route.fulfill({ status: 404, json: { detail: "Session inconnue" } });
      if (delay && target.pathname === "/api/state" && target.searchParams.get("key") === "multidevises/croisement") {
        delay = false;
        await new Promise(resolve => setTimeout(resolve, 5300));
      }
      return route.continue();
    });
    const page = await context.newPage();
    page.setDefaultTimeout(12000);
    const check = async (p, label) => {
      await p.locator(".session strong").filter({hasText: label}).waitFor();
      assert.equal(await p.locator(".market select").count(), 0);
      assert.equal(await p.locator(".basket-grid button").count(), label === "Multicrypto" ? 24 : 0);
    };
    const swap = async label => {
      await page.locator(".session").click();
      await page.getByRole("button", {name: label + " · Campagne 30 jours · Croisement", exact:true}).click();
      await check(page, label);
    };
    await page.goto(url);
    await check(page, "BTC + ETH");
    await page.locator(".pairs button").filter({hasText:"ETH/EUR"}).click();
    delay = true;
    await swap("Multicrypto");
    assert.equal(await page.locator(".marketpair").innerText(), "SOL/EUR");
    const buttons = page.locator(".basket-grid button");
    for (const button of await buttons.all()) {
      const pair = await button.getAttribute("aria-label");
      await button.click();
      assert.equal(await button.getAttribute("aria-pressed"), "true");
      assert.equal(await page.locator(".marketpair").innerText(), pair);
      await page.getByRole("img", {name: "Évolution · " + pair, exact: true}).waitFor();
    }
    await page.locator('.basket-grid button[aria-label="XRP/EUR"]').click();
    await page.reload();
    await check(page, "Multicrypto");
    assert.equal(await page.locator(".marketpair").innerText(), "XRP/EUR");
    await page.locator("button.refresh").click();
    await page.getByText("Affichage actualisé", {exact:true}).waitFor();
    await check(page, "Multicrypto");
    await page.locator('nav button[title="Agents IA"]').click();
    await page.locator(".agents").waitFor();
    assert.equal(await page.getByLabel("Paire Kraken",{exact:true}).count(),0);
    for (const [mode, pair] of [
      ["BTC + ETH", "ETH/EUR"], ["Multicrypto", "XRP/EUR"],
      ["BTC + ETH", "ETH/EUR"], ["Multicrypto", "XRP/EUR"],
    ]) {
      await swap(mode);
      assert.deepEqual(await page.locator(".agents h2").allTextContents(), ["Analyse de " + pair]);
      assert.equal(await page.locator(".events").count(), 1);
    }
    await page.locator('.basket-grid button[aria-label="ETH/EUR"]').click();
    await page.locator('nav button[title="Vue d’ensemble"]').click();
    assert.equal(await page.locator(".marketpair").innerText(), "ETH/EUR");
    const other = await context.newPage();
    await other.goto(url);
    await check(other, "BTC + ETH");
    await page.reload();
    await check(page, "Multicrypto");
    await swap("BTC + ETH");
    assert.equal(await page.locator('.pairs button[aria-pressed="true"]').innerText().then(s=>s.includes("ETH/EUR")), true);
    await page.reload();
    await check(page, "BTC + ETH");
    await page.evaluate(() => sessionStorage.setItem("cryptrading.session", "missing/croisement"));
    await page.reload();
    await check(page, "BTC + ETH");
    assert.equal(await page.evaluate(() => sessionStorage.getItem("cryptrading.session")), "phase5/croisement");
    await other.setViewportSize({width:390, height:844});
    await other.goto(url + "/?session=multidevises/croisement");
    await other.locator(".basket-grid").waitFor();
    assert.equal(await other.locator(".basket-grid button").count(), 24);
    await other.locator('.basket-grid button[aria-label="LINK/EUR"]').click();
    assert.equal(await other.locator(".marketpair").innerText(), "LINK/EUR");
    assert(await other.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    for (const [label, mode] of [["Multicrypto","multi"],["BTC + ETH","duo"]]) {
      await page.locator('nav button[title="Sessions"]').click();
      await page.locator(".sessionlist").filter({hasText:label}).getByRole("button",{name:"Nouvelle session"}).click();
      assert.equal(await page.getByLabel("Mode de simulation").inputValue(), mode);
      await page.locator(".riskgrid input[required]").first().fill("essai-02");
      assert(await page.locator(".riskgrid").evaluate(form => form.checkValidity()));
    }
    await page.locator('nav button[title="Actualités"]').click();
    await page.locator('nav button[title="Paramètres"]').click();
    await page.locator(".generalgrid").waitFor();
    assert.equal(await page.locator('.settingtabs [aria-pressed=true]').innerText(), "Général");
    await page.locator(".settingtabs").getByText("Intelligence artificielle").click();
    await page.getByLabel("Modèle local",{exact:true}).waitFor();
    assert(await page.getByLabel("Modèle local",{exact:true}).locator("option").count() > 0);
    await page.getByText("Sessions et risque", {exact:true}).click();
    await page.locator(".currentgrid").waitFor();
    console.log("OK · 24 graphiques, choix par session, rechargement, onglets indépendants, session absente et lien mobile");
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
