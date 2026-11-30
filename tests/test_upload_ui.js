// Run with node tests/test_upload_ui.js; mocked API and DOM, no browser needed.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../tablebuddy/static/index.html'),'utf8');
const refresh=source.match(/^async function refresh\(.*$/m)[0];
const upload=source.match(/^async function upload\(.*$/m)[0];
const nodes=new Map(), buttons=[]; let tables=[], views=[], error='';
function element(){return {value:'',children:[],dataset:{},classList:{add(){},remove(){}},replaceChildren(){this.children=[]},append(n){this.children.push(n)}}}
const $=id=>{if(!nodes.has(id))nodes.set(id,element());return nodes.get(id)};
function el(tag,text,parent){let e=element();e.textContent=text;if(parent)parent.append(e);if(tag==='button')buttons.push(e);return e}
const ctx=vm.createContext({$,el,Map,encodeURIComponent,FormData:class{append(k,v){this.file=v}},document:{querySelectorAll:()=>buttons},api:async(path,opts)=>{if(path==='tables')return tables;if(opts.body.file.fail)throw Error('bad file');let f=opts.body.file;for(let sheet of f.sheets)tables.push({table:'t'+(tables.length+1),upload_id:f.id,file:f.name,sheet,rows:1,columns:{row:'BIGINT',score:'DOUBLE'}});return [...tables]},action:async fn=>{try{await fn();error=''}catch(e){error=e.message}},rawSelections:new Map(),tableData:new Map(),groupsOpen:new Map(),availableTables:[],updateScope:()=>{},current:'',offset:0,viewSerial:0,view:async()=>{views.push(ctx.current)}});
vm.runInContext(refresh+'\n'+upload,ctx);
(async()=>{await ctx.upload([{id:'a',name:'a.xlsx',sheets:['First','Second']}]);assert.equal(ctx.current,'t1');assert.equal($('viewtitle').textContent,'a.xlsx / First（SQL: t1）');await ctx.upload([{id:'b',name:'b.csv',sheets:['']},{id:'c',name:'c.xlsx',sheets:['A','B']}]);assert.equal(ctx.current,'t3');assert.equal($('viewtitle').textContent,'b.csv（SQL: t3）');await ctx.upload([{id:'d',name:'a.xlsx',sheets:['New']},{fail:true}]);assert.equal(ctx.current,'t6');assert.equal(error,'bad file');assert.deepEqual(views,['t1','t3','t6']);console.log('Upload UI: 3 scenarios passed')})().catch(e=>{console.error(e);process.exitCode=1});
