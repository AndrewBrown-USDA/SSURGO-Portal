let activeJobId = null;
let cancelRequested = false;
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
async function readJson(response){const text=await response.text();let data;try{data=JSON.parse(text)}catch(_){throw new Error(`Non-JSON Python downloader response (HTTP ${response.status})`)}if(!response.ok)throw new Error(data.error||`HTTP ${response.status}`);return data}
async function poll(jobId){
  while(true){
    const status=await readJson(await fetch(`http://127.0.0.1:8083/pythonDownloader/status/${jobId}`));
    for(const e of status.events||[]){
      if(e.type==='phase') postMessage({name:'download-phase',message:e.message});
      else if(e.type==='attempt' && e.attempt>1) postMessage({name:'download-retry',areaSymbol:e.areaSymbol,attempt:e.attempt});
      else if(e.type==='result') postMessage({name:'download-status',file:{areaSymbol:e.areaSymbol,areaName:e.areaName||'',fileName:e.fileName||''},success:Boolean(e.success),error:e.error||'',attempts:e.attempts||1,bytes:e.bytes||0,seconds:e.seconds||0});
      else if(e.type==='fatal') throw new Error(e.error||'Python downloader failed');
    }
    if(['completed','completed-with-errors','cancelled','error'].includes(status.status)) return status;
    await wait(350);
  }
}
onmessage=async event=>{
 const d=event.data||{};
 if(d.command==='return-urls'){postMessage({name:'urls-set'});return}
 if(d.command==='stop-download'){cancelRequested=true;if(activeJobId){try{await fetch(`http://127.0.0.1:8083/pythonDownloader/cancel/${activeJobId}`,{method:'POST'})}catch(_){}}return}
 if(d.command!=='download')return;
 cancelRequested=false;
 try{
   const started=await readJson(await fetch('http://127.0.0.1:8083/pythonDownloader/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({destination:d.destination,overwrite:d.overwrite,items:(d.items||[]).map(item=>[item.areaSymbol,item.fileName])})}));
   activeJobId=started.jobId; const final=await poll(activeJobId); activeJobId=null;
   postMessage({name:(cancelRequested||final.status==='cancelled')?'download-cancelled':'download-complete'});
 }catch(error){activeJobId=null;postMessage({name:'download-error',error:error.message||String(error)})}
};
