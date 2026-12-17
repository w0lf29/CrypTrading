const { chromium }=require("playwright"),assert=require("node:assert/strict");
(async()=>{
 const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL});
 try{
 const p=await browser.newPage({storageState:process.env.CT_BROWSER_STATE,viewport:{width:1380,height:940}});
 p.setDefaultTimeout(7500);
 const errors=[];
 p.on('pageerror',e=>errors.push(e.message));
 await p.route("**/*",route=>route.request().method()==="GET"?route.continue():route.abort());
 await p.goto(process.env.DASHBOARD_URL);
 const nav=title=>p.locator('nav button[title="'+title+'"]').click();
 const shot=async label=>{
   await p.waitForTimeout(300);
   if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+label+".png",fullPage:true});
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),label)
 };
 await nav("Comparateur");
 await p.locator(".ranking").waitFor();
 assert.equal(await p.locator(".ranking tbody tr").count(),12);
 await shot("compare");
 await p.locator(".ranking button").first().click();
 await p.getByLabel("Variante",{exact:true}).selectOption("complet");
 assert.equal(await p.locator(".ranking tbody tr").count(),4);
 await p.setViewportSize({width:390,height:844});await shot("mobile");
 await p.setViewportSize({width:1380,height:940});
 await nav("Agents IA");
 await p.locator(".auditlink").click();
 await p.locator(".audit .verdict").waitFor();
 await p.keyboard.press("Escape");
 await p.locator(".events button.link").first().click();
 await p.locator(".audit .verdict").waitFor();
 await shot("audit");await p.keyboard.press("Escape");
 await nav("Actualités");
 await p.getByText("Gérer les sources").click();
 await p.locator(".sourceedit").first().waitFor();
 assert.equal(await p.locator(".sourceedit [aria-checked=true]").count(),7);
 assert.equal(await p.locator(".sourceedit [aria-checked=false]").count(),4);
 await shot("sources");
 await p.setViewportSize({width:390,height:844});await shot("phonesources");
 await p.setViewportSize({width:1380,height:940});
 await nav("État des services");await p.locator(".service").first().waitFor();
 assert.equal(await p.locator("aside .server, main .cardhead button").count(),0);
 assert.equal(await p.getByText("Serveur local",{exact:true}).count(),0);
 for(const link of await p.locator('link[rel="icon"],link[rel="apple-touch-icon"]').all()){
   const size=await link.evaluate(async el=>{const img=new Image();img.src=el.href;await img.decode();return img.naturalWidth});
   assert(size>=16);
 }
 await nav("Sessions");await p.locator(".sessionrow").first().waitFor();
 assert.deepEqual(errors,[]);
 console.log("OK · comparateur, décisions, sources, services, sessions, mobile")
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
