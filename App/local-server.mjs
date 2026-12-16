import http from "node:http";
import worker from "./dist/server/index.js";
const port=Number(process.env.PORT||8787);
http.createServer(async(req,res)=>{
  try{
    const request=new Request("http://localhost:"+port+(req.url||"/"),{method:req.method,headers:req.headers});
    const response=await worker.fetch(request);res.writeHead(response.status,Object.fromEntries(response.headers));res.end(Buffer.from(await response.arrayBuffer()));
  }catch(e){res.writeHead(500);res.end("Server error");}
}).listen(port,"127.0.0.1",()=>console.log("Chitranji preview at http://127.0.0.1:"+port));
