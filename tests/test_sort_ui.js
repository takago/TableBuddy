const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../tablebuddy/static/index.html'),'utf8');
class Node {constructor(tag,text){this.tag=tag;this.textContent=text;this.children=[];this.attrs={};}setAttribute(k,v){this.attrs[k]=v;}}
function el(tag,text,parent){let n=new Node(tag,text);if(parent)parent.children.push(n);return n;}
const ctx=vm.createContext({el});vm.runInContext(source.slice(source.indexOf('function nextSort('),source.indexOf('function renderTable(')),ctx);
let state={index:-1,ascending:true};function header(index){let tr=new Node('tr');ctx.sortHeader(tr,'得点',index,{...state,change:n=>state=n});return tr.children[0];}
for(let [expected,arrow,aria] of [[2,'↕','none'],[2,'↑','ascending'],[-1,'↓','descending']]){let th=header(2);assert.equal(th.attrs['aria-sort'],aria);assert.equal(th.children[0].children[0].textContent,arrow);th.children[0].onclick();assert.equal(state.index,expected);}
assert.equal(header(2).attrs['aria-sort'],'none');header(2).children[0].onclick();header(1).children[0].onclick();assert.equal(state.index,1);assert.equal(state.ascending,true);
// Verify that result sort runs before pagination and preserves missing values.
let output;const controls=[];function mockEl(tag,text,parent){let n=new Node(tag,text);n.value='';if(parent){parent.children.push(n);if(tag==='option'&&parent.children.length===1)Object.defineProperty(n,'value',{set(v){parent.value=String(v)}});}if(tag==='select')controls.push(n);return n;}
const ctx2=vm.createContext({el:mockEl,fieldPicker:()=>{},renderTable:()=>{},table:(p,c,r,start,sel,raw,nums,sorting)=>{output={r,sorting,start}}});vm.runInContext(source.slice(source.indexOf('function numericSortKey('),source.indexOf('let availableTables=')),ctx2);
let rows=Array.from({length:210},(_,i)=>[210-i]);rows.push([null],[0]);ctx2.resultTable(new Node('div'),{columns:['点数'],rows});output.sorting.change({index:0,ascending:true});assert.equal(output.r[0][0],0);assert.equal(output.r.length,200);output.sorting.change({index:0,ascending:false});assert.equal(output.r[0][0],210);output.sorting.change({index:-1,ascending:true});assert.equal(output.r[0][0],210);assert.equal(output.start,0);
console.log('Column sorting UI: passed');

let values=['1','10','2','001','-2.5','0','1e2','9007199254740993','9007199254740992',null,'','abc'];
assert.deepEqual([...values].sort((a,b)=>ctx2.compareCells(a,b,1)),['-2.5','0','1','001','2','10','1e2','9007199254740992','9007199254740993','abc',null,'']);
assert.deepEqual([...values].sort((a,b)=>ctx2.compareCells(a,b,-1)),['abc','9007199254740993','9007199254740992','1e2','10','2','1','001','0','-2.5',null,'']);
ctx2.resultTable(new Node('div'),{columns:['番号'],rows:[['1'],['10'],['2'],['001'],[null]]});output.sorting.change({index:0,ascending:true});assert.equal(JSON.stringify(output.r),JSON.stringify([['1'],['001'],['2'],['10'],[null]]));
console.log('Numeric string sorting: passed');
