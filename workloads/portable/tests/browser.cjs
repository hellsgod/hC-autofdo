// SPDX-License-Identifier: GPL-3.0-or-later
// Run the actual page script against a small DOM model and the loopback server.
const base = process.argv.at(-1), netFetch = fetch;
global.fetch = (path,opts) => netFetch(new URL(path,base),opts);
global.innerHeight=800;
global.scrollY=0;
global.scrollTo=(x,y)=>global.scrollY=Math.round(y);
global.requestAnimationFrame=fn=>setTimeout(()=>fn(performance.now()),16);
global.cancelAnimationFrame=clearTimeout;
global.document={hidden:false,documentElement:{scrollHeight:60000},querySelector:()=>({}),
  body:{classList:{add(){},remove(){}}}};
global.EventSource=class {
  constructor(path){this.read(path).catch(e=>{console.error(e);process.exit(2)})}
  async read(path){
    let buf='';
    const r=await fetch(path);
    for await(const part of r.body){
      buf+=Buffer.from(part).toString();
      let end;
      while((end=buf.indexOf('\n\n'))>=0){
        const item=buf.slice(0,end);buf=buf.slice(end+2);
        if(item.startsWith('data: '))await this.onmessage({data:item.slice(6)});
      }
    }
    process.exit(0);
  }
};
(async()=>{
  if(!(await (await fetch('')).text()).includes('browser.js'))process.exit(3);
  require('../browser.js');
})();
