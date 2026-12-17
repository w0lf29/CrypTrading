const {chromium}=require("playwright"),assert=require("node:assert/strict"),path=require("node:path");
(async()=>{
 const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL});
 try{
 const p=await browser.newPage({storageState:process.env.CT_BROWSER_STATE,viewport:{width:1360,height:940}});
 const errors=[];
 p.setDefaultTimeout(7500);
 p.on("pageerror",err=>errors.push(err.message));
 await p.route("**/*",async route=>{
   const r=route.request(),url=new URL(r.url());
   if(r.method()!=="GET")return route.abort();
   if(process.env.LOCAL_BUNDLE && ["/static/app.js","/static/app.css"].includes(url.pathname))
      return route.fulfill({path:path.join(__dirname,"../cryptrading",url.pathname)});
   if(process.env.LOCAL_BUNDLE && url.pathname==="/api/state"){
     const response=await route.fetch(),data=await response.json(),c=data.campaign;
     if(c&&!data.timing)data.timing={start:c.start,end:c.end,seconds:c.end-c.start,expired:c.finished};
     return route.fulfill({response,json:data});
   }
   return route.continue();
 });
 const nav=title=>p.locator('nav button[title="'+title+'"]').click();
 const heading=title=>p.getByRole("heading",{level:1,name:title,exact:true}).waitFor();
 const stop=p.getByRole("button",{name:"Arrêter le suivi",exact:true});
 await p.goto(process.env.DASHBOARD_URL);
 await heading("Vue d’ensemble");
 assert.equal(await stop.count(),0);
 await p.locator("header .purchaseToggle").waitFor();
 assert.equal(await p.locator(".context").count(),0);
 for(const width of [320,390,768,1150,1310,1360]){
   await p.setViewportSize({width,height:900});
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"header "+width);
   if(process.env.SHOTS && [390,1360].includes(width))await p.screenshot({animations:"disabled",path:process.env.SHOTS+"top"+width+".png",clip:{x:0,y:0,width,height:190}});
 }
 const plot=p.locator(".market .plot");
 await plot.focus();
 await p.keyboard.press("Home");
 const first=await plot.locator(".tooltip").innerText();
 await p.keyboard.press("End");
 assert.notEqual(await plot.locator(".tooltip").innerText(),first);
 await p.keyboard.press("Escape");
 assert.equal(await plot.locator(".tooltip").count(),0);
 await p.setViewportSize({width:390,height:900});
 const menu=p.locator("header .mobile");
 await menu.click();
 await p.locator("nav [aria-current]:focus").waitFor();
 await p.keyboard.press("Escape");
 await p.locator("header .mobile:focus").waitFor();
 for(const [name,selector] of [["Journal",".events"],["Portefeuilles",".detailed table"],["Comparateur",".ranking"]]){
   await menu.click();
   await nav(name);
   await heading(name);
   await p.locator(selector+" tbody tr").first().waitFor();
   assert(await p.locator(selector).evaluate(el=>el.scrollWidth<=el.parentElement.clientWidth),name);
 }
 await p.setViewportSize({width:1360,height:940});
 await nav("Sessions");await heading("Sessions");await p.reload();await heading("Sessions");
 await p.locator(".inspectsession").last().click();
 await p.getByRole("heading",{name:"Paramètres de la session"}).waitFor();
 await p.locator(".sessiondetails .assets span").first().waitFor();
 assert.equal(await p.locator(".sessiondetails .assets span").count(),24);
 await p.keyboard.press("Escape");
 await p.locator(".helpbar a").click();await heading("Documentation");
 await p.locator('a[href="#documentation/risque"]').click();
 await p.reload();await p.locator("article h2").filter({hasText:"Limites de risque"}).waitFor();
 await p.goBack();await p.locator("article h2").filter({hasText:"Sessions"}).waitFor();
 await nav("Paramètres");await p.getByText("Sessions et risque",{exact:true}).click();
 await stop.waitFor();
 assert.equal(await p.locator(".riskgrid").count(),0);
 await p.locator(".editduration").click();
 await p.getByLabel("Durée totale",{exact:true}).fill("45");
 await p.getByText(/Nouvelle fin/).waitFor();
 if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+"current.png"});
 let proposed;
 await p.route("**/api/sessions/duration",route=>{
   proposed=route.request().postDataJSON();
   return route.fulfill({json:{ok:true}});
 });
 await p.locator(".schedule .primary").click();
 await p.getByText("Paramètres enregistrés",{exact:true}).waitFor();
 assert.equal(proposed.hours,45*24);
 assert.equal(proposed.key,"phase5/croisement");
 assert(Number.isInteger(proposed.previous_end));
 await p.locator(".schedule form button[type=button]").click();
 await stop.click();await p.locator("dialog").waitFor();await p.keyboard.press("Escape");
 await p.reload();await stop.waitFor();assert.equal(await p.locator("dialog").count(),0);
 await p.setViewportSize({width:390,height:844});
 await p.locator(".editduration").click();
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"current mobile");
 if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+"duration-mobile.png",animations:"disabled"});
 await p.setViewportSize({width:1360,height:940});
 await p.locator(".sessionviews").getByText("Nouvelle session").click();
 await p.getByLabel("Mode de simulation").selectOption("multi");
 await p.reload();await p.locator(".riskgrid").waitFor();
 assert.equal(await stop.count(),0);
 await p.getByLabel("Unité de durée").selectOption("24");
 await p.getByLabel("Durée totale",{exact:true}).fill("14");
 assert.equal(await p.getByLabel("Mode de simulation").inputValue(),"multi");
 await p.getByLabel("Devise de la session").selectOption("USD");
 await p.getByLabel("Rechercher une crypto").fill("SOL");
 await p.locator(".tickerlist button").filter({hasText:/^SOL$/}).click();
 await p.getByRole("button",{name:"Retirer SOL",exact:true}).waitFor();
 assert.match(await p.locator(".estimate").innerText(),/,\d{2} \$/);
 if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+"markets.png"});
 await p.setViewportSize({width:390,height:844});
 for(const name of ["risk","guide"]){
 if(name==="guide")await p.locator(".riskgrid a").click();
 if(name==="guide")await heading("Documentation");
 await p.waitForTimeout(300);
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),name);
 if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+name+".png"});
 }
 for(const slug of ["x","docker","installation","reel"]){
   await p.locator('.chapters a[href="#documentation/'+slug+'"]').click();
   await p.locator('.chapters a[aria-current][href="#documentation/'+slug+'"]').waitFor();
   if(slug==="x")assert.equal(await p.locator("article pre").count(),2);
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),slug);
 }
 const actions=[];
 const key=(await (await p.request.get(new URL("/api/state",process.env.DASHBOARD_URL).href)).json()).key;
 await p.route("**/api/command",route=>{
   actions.push(route.request().postDataJSON());
   return route.fulfill({json:{ok:true}});
 });
 await p.route("**/api/state*",async route=>{
   const response=await route.fetch();
   const state=await response.json();
   return route.fulfill({response,json:{...state,paused:actions.at(-1)?.action==="pause"}});
 });
 await p.getByRole("button",{name:"Suspendre les achats",exact:true}).click();
 await p.getByRole("button",{name:"Reprendre les achats",exact:true}).click();
 await p.locator("dialog .primary").click();
 await p.getByRole("button",{name:"Suspendre les achats",exact:true}).waitFor();
 assert.deepEqual(actions,[{key,action:"pause"},{key,action:"resume"}]);
 assert.deepEqual(errors,[]);
 console.log("OK · navigation, retour, actualisation, paramètres, annulation et mobile");
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
