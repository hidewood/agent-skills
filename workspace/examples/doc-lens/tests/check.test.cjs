const test=require("node:test");
const assert=require("node:assert/strict");
const vm=require("node:vm");
const fs=require("node:fs");
const root=require("node:path").resolve(__dirname,"..");
const context=vm.createContext({});
for(const file of ["search","citation"]){
  vm.runInContext(fs.readFileSync(root+"/src/"+file+".js","utf8"),context,{timeout:800});
}
const pages=["核心模块在本地执行。","Only GPT reviews.","gpt 记录。GPT 复核。","第四页讨论核心。"];
test("中文匹配多页",()=>assert.deepEqual(Array.from(context.findPages(pages,"核心")),[1,4]));
test("大小写、去空格、去重",()=>assert.deepEqual(Array.from(context.findPages(pages,"  GpT ")),[2,3]));
test("无结果与空查询",()=>{for(const q of ["","   ","NOTFOUND"])assert.equal(context.findPages(pages,q).length,0)});
test("符号是普通文本",()=>assert.deepEqual(Array.from(context.findPages(pages,".")),[2]));
test("引用",()=>assert.equal(context.citePage(17),"p. 17"));
test("无效页码",()=>{for(const x of [0,-1,"2",1.1,null])assert.equal(context.citePage(x),"")});
