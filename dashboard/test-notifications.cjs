// Browser regression test. Intercept every notification request and block other writes.
const {chromium}=require("playwright"),assert=require("node:assert/strict");
(async()=>{
  const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL});
  try {
    const p=await browser.newPage({storageState:process.env.CT_BROWSER_STATE});
    p.setDefaultTimeout(9000);
    const errors=[];
    p.on("pageerror",error=>errors.push(error.message));
    let saved={channel:"",options:[],trades:true,incidents:true,reports:true},payload;
    await p.route("**/*",route=>{
      const req=route.request(),url=new URL(req.url());
      if(url.pathname==="/api/notifications"){
        if(req.method()==="POST"){
          payload=req.postDataJSON();
          const {channel,trades,incidents,reports}=payload;
          saved={channel,trades,incidents,reports,options:payload.remove?[]:["telegram"]};
        }
        return route.fulfill({json:saved});
      }
      return req.method()==="GET"?route.continue():route.abort();
    });
    await p.goto(process.env.DASHBOARD_URL+"/#parametres/notifications");
    await p.locator(".settingtabs button[aria-pressed=true] svg.lucide-bell").waitFor();
    assert.match(await p.locator('link[rel=icon][type="image/svg+xml"]').getAttribute("href"),/logo\.svg/);
    const form=p.locator(".notificationform"),choose=form.locator("select");
    for(const width of [320,390,1360]){
      await p.setViewportSize({width,height:900});
      for(const [key,n] of Object.entries({discord:1,ntfy:2,gotify:2,telegram:2})){
        await choose.selectOption(key);
        assert.equal(await form.locator("input[type=password]").count(),n);
        assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),key+" "+width);
      }
    }
    await form.locator("[name=token]").fill("123:dummy");
    await form.locator("[name=chat_id]").fill("-100");
    await form.locator(".primary").click();
    await form.locator(".destinationActions").waitFor();
    assert.deepEqual(payload.destination,{token:"123:dummy",chat_id:"-100"});
    await form.locator(".destinationActions button").first().click();
    assert.equal(await form.locator("[name=token]").inputValue(),"");
    await form.locator(".destinationActions button").first().click();
    p.once("dialog", dialog=>dialog.accept());
    await form.locator(".destinationActions button").last().click();
    await form.locator(".destinationActions").waitFor({state:"detached"});
    assert.equal(payload.remove,"telegram");
    assert.deepEqual(errors,[]);
    console.log("OK · notifications, credentials, deletion, favicon, mobile");
  } finally {await browser.close()}
})()
