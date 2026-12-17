const {chromium}=require("playwright"),assert=require("node:assert/strict");
(async()=>{
 const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL});
 try{
 const p=await browser.newPage({storageState:process.env.CT_BROWSER_STATE,viewport:{width:1360,height:940}});
 p.setDefaultTimeout(7500);
 const errors=[];
 p.on("pageerror",err=>{console.log(err.message);errors.push(err.message)});
 await p.route("**/*",route=>{
   const r=route.request();
   if(r.method()==="GET"||new URL(r.url()).pathname==="/api/ollama/test")return route.continue();
   return route.abort()
 });
 async function shot(name,width=1360){
   await p.setViewportSize({width,height:940});await p.waitForTimeout(300);
   if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+name+".png",fullPage:true});
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),name);
 }
 const nav=title=>p.locator('nav button[title="'+title+'"]').click();
 const byText=text=>p.getByText(text,{exact:true});
 await p.goto(process.env.DASHBOARD_URL);await nav("Paramètres");
    await p.locator(".generalgrid").waitFor();
    assert.equal(await p.locator('.settingtabs [aria-pressed=true]').innerText(), "Général");
    await p.locator(".settingtabs").getByText("Intelligence artificielle").click();
 if(process.env.TEST_OLLAMA_HOST) await p.getByLabel("Tailscale",{exact:true}).fill(process.env.TEST_OLLAMA_HOST);
 await p.locator(".testlink").first().click();await p.locator(".setup small").nth(1).waitFor();
 console.log(await p.locator(".setup small").allTextContents());
 const sel=p.getByLabel("Sélection du modèle",{exact:true});
 console.log("Sélection initiale", await sel.inputValue());
 await sel.selectOption("free");
 await p.locator(".routerpick option:not([disabled])").first().waitFor({state:"attached",timeout:20000});
 await shot("IA");
 await p.getByRole("switch").click();
 await byText("Seul OpenRouter gratuit sera utilisé.").waitFor();
 await shot("off",390);
 await sel.selectOption("auto");
 await sel.selectOption("paid");
 await p.locator(".routerpick select").selectOption({index:1});
 assert.equal(await p.locator(".quotafigure").count(),0);
 await p.locator(".routerform input[type=number]").fill("140");
 assert(await p.locator(".routerform .primary").isDisabled());
 await p.locator(".consent input").check();
 assert(await p.locator(".routerform .primary").isEnabled());
 await byText("Remplacer la clé").click();
 assert.equal(await p.locator(".routerform input[type=password]").inputValue(),"");
 await byText("Général").click();
 await p.getByLabel("Thème").selectOption("light");await shot("general");
 await p.getByLabel("Langue").selectOption("en");
 await byText("Preferences").waitFor();
 await shot("en",390);
 await shot("generalEN");
 await nav("Overview");await shot("light");
 for (const title of ["Portfolios","AI agents","News","Compare","Activity","Sessions","Service status","Settings"])await nav(title);
 await byText("General").click();
 await p.getByLabel("Theme").selectOption("dark");
 await p.getByLabel("Language").selectOption("fr");
 await byText("Préférences").waitFor();
 assert.deepEqual(errors,[]);
 console.log("OK · paramètres, modèles, changement de langue, thème et documentation")
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
