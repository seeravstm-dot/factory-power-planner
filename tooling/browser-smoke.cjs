const {chromium} = require("playwright-core");
const bin = require("@sparticuz/chromium");
const assert = require("node:assert/strict");
(async()=>{
 const browser=await chromium.launch({executablePath:await bin.executablePath(),args:[...bin.args,"--no-proxy-server"]});
 try {
  const page=await browser.newPage({viewport:{width:1360,height:1120}});
  const issues=[];page.on("pageerror",e=>issues.push(e.message));
  await page.goto("http://127.0.0.1:18767");
  await page.waitForFunction(()=>document.querySelector("#rev").textContent==="#0");
  await page.locator("#plan").click();
  await page.waitForFunction(()=>document.querySelector("#status").textContent.includes("Сценарий не меняет"));
  const peak=parseInt(await page.locator("#peak").textContent(),10);
  assert(peak<=110);assert.equal(await page.locator("#over").textContent(),"0 слотов");
  assert(await page.locator("#apply").isDisabled());
  if (process.argv[2]) await page.screenshot({path:process.argv[2],fullPage:true});
  await page.locator("#cap").focus();
  await page.keyboard.press("Home");
  await page.locator("#plan").click();
  await page.waitForFunction(()=>document.querySelector("#status").textContent.includes("Нет допустимого плана"));
  await page.locator("#live").click();
  await page.waitForFunction(()=>!document.querySelector("#apply").disabled);
  await page.locator("#apply").click();
  await page.waitForFunction(()=>document.querySelector("#rev").textContent==="#1");
  assert.deepEqual(issues,[]);
  console.log({peak,lines:await page.locator("#timeline .machine").count(),failures:issues.length});
 } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
