const {chromium}=require('playwright');const fs=require('fs');
(async()=>{
 const [tpl,views,out]=[process.argv[2],process.argv[3],process.argv[4]];
 let html=fs.readFileSync(tpl,'utf8').replace('__PARTS__',fs.readFileSync('parts.json','utf8')).replace('__VIEWS__',fs.readFileSync(views,'utf8'));
 fs.writeFileSync('page.html',html);
 const b=await chromium.launch({args:['--use-gl=swiftshader','--enable-unsafe-swiftshader']});
 const p=await b.newPage({viewport:{width:1600,height:1240},deviceScaleFactor:1});
 p.on('console',m=>console.log('console:',m.text()));p.on('pageerror',e=>console.log('err:',e.message));
 await p.goto('file://'+process.cwd()+'/page.html');await p.waitForFunction('window.DONE===true',{timeout:120000});
 await p.screenshot({path:out});await b.close();
})();
