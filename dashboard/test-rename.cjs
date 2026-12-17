const { chromium }=require("playwright"),assert=require("node:assert/strict"),path=require("node:path");
(async()=>{
 const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL});
 try{
 const page=await browser.newPage({storageState:process.env.CT_BROWSER_STATE,viewport:{width:1360,height:900}});
 page.setDefaultTimeout(5500);
 const errors=[],names={};
 page.on("pageerror",e=>errors.push(e.message));
 await page.route("**/*",async route=>{
   const req=route.request(),u=new URL(req.url());
   if(req.method()!=="GET"){
     if(u.pathname!=="/api/sessions/rename")return route.abort();
     const {key,name}=req.postDataJSON();
     names[key]=name;
     return route.fulfill({json:{name}})
   }
   if(["/static/app.js","/static/app.css"].includes(u.pathname)&&process.env.LOCAL_BUNDLE)
     return route.fulfill({path:path.join(__dirname,"../cryptrading",u.pathname)});
   if(u.pathname==="/api/state"){
     const response=await route.fetch(), data=await response.json();
     return route.fulfill({json:{...data,names:{...data.names,...names}}})
   }
   return route.continue()
 });
 await page.goto(process.env.DASHBOARD_URL+"/?session=phase5/croisement");
 const picker=page.locator("header .session");
 await picker.waitFor();
 assert.equal(await page.getByRole("button",{name:/Changer de session/}).count(),1);
 await page.locator('nav button[title="Sessions"]').click();
 const value="Épargne régulière · Suivi des grandes capitalisations décembre";
 await page.locator(".renamebutton").first().click();
 await page.locator(".renameform input").fill("   ");
 assert(await page.locator(".renameform .primary").isDisabled());
 await page.locator(".renameform input").fill(value);
 await page.locator(".renameform .primary").click();
 await picker.getByText(value).waitFor();
 await page.locator(".toast").waitFor({state:"hidden"});
 for(const width of [1360,1141,900,390,320]){
  await page.setViewportSize({width,height:900});await page.waitForTimeout(300);
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"width "+width);
  if(process.env.SHOTS&&[1360,390].includes(width))await page.screenshot({path:process.env.SHOTS+"names"+width+".png"});
 }
 await page.reload();await picker.getByText(value).waitFor();
 await picker.click();await page.locator(".sessionitem").filter({hasText:value}).waitFor();
 assert.deepEqual(errors,[]);
 console.log("OK · sélecteur unique, renommage simulé, accents, rechargement, 5 largeurs");
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
