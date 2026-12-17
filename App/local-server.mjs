import http from "node:http";
import {readFile} from "node:fs/promises";
import worker from "./dist/server/index.js";
const port=Number(process.env.PORT||8787);
const OCR_ASSETS={async fetch(request){
 const pathname=new URL(request.url).pathname;
 if(!/^\/ocr\/[a-z0-9._-]+$/i.test(pathname))return new Response("Not found",{status:404});
 try{return new Response(await readFile(new URL("./dist/assets"+pathname,import.meta.url)))}catch{return new Response("Not found",{status:404})}
}};
http.createServer(async(req,res)=>{
 try{
  const request=new Request("http://localhost:"+port+(req.url||"/"),{method:req.method,headers:req.headers});
  const response=await worker.fetch(request,{OCR_ASSETS});res.writeHead(response.status,Object.fromEntries(response.headers));res.end(Buffer.from(await response.arrayBuffer()));
 }catch{res.writeHead(500);res.end("Server error");}
}).listen(port,"127.0.0.1",()=>console.log("Chitranji preview at http://127.0.0.1:"+port));
