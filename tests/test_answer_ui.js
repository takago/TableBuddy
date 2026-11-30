// Mock DOM regression test for answer layout (not a browser rendering test).
const assert=require('node:assert/strict'), fs=require('node:fs'), vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../tablebuddy/static/index.html'),'utf8');
class Node {constructor(tag,text){this.tag=tag;this.textContent=text??'';this.children=[];this.open=false;} append(n){n.remove();this.children.push(n);n.parent=this;} remove(){if(this.parent){this.parent.children=this.parent.children.filter(x=>x!==this);this.parent=null;}} insertBefore(n,b){n.remove();this.children.splice(this.children.indexOf(b),0,n);n.parent=this;} scrollIntoView(){}}
let root=new Node('div');function el(tag,text,parent){let n=new Node(tag,text);if(parent)parent.append(n);return n;}
const ctx=vm.createContext({el,$:()=>root,resultTable:(host,r,controls)=>{el('table','table',host);el('input','search',controls);return new Set(r.columns.map((_,i)=>i));}});
vm.runInContext(source.slice(source.indexOf('function scopeLabel('),source.indexOf('const groupsOpen=')),ctx);
vm.runInContext(source.slice(source.indexOf('function render(q,d)'),source.indexOf("\n$('ask').onclick")),ctx);
function render(rows,columns=['人数'],message='AI説明'){root=new Node('div');ctx.render('質問',{result:{id:'r',rows,columns,sql:'SELECT 1',elapsed:0},message,logs:[{sql:'SELECT 1'}]});return root.children[0];}
function find(n,cls){return n.className===cls?n:n.children.map(x=>find(x,cls)).find(Boolean);}
function has(n,tag){return n.tag===tag||n.children.some(x=>has(x,tag));}
let a=render([[60]]);assert.equal(find(a,'answer-value').textContent,'60');assert.equal(a.children[1].className,'answer-metrics');assert(has(find(a,'answer-detail'),'table'));assert(!find(a,'answer-detail').open);
a=render([[0,12]],['件数','平均']);assert.equal(find(a,'answer-value').textContent,'0');assert.equal(find(a,'answer-metrics').children.length,2);
a=render([]);assert.equal(a.children[1].textContent,'該当するデータはありません．');assert(has(find(a,'answer-detail'),'table'));
a=render([[1],[2]]);assert.equal(a.children[1].textContent,'抽出結果：2件');assert(a.children.some(x=>x.tag==='div'&&has(x,'table')));assert(!has(find(a,'answer-detail'),'table'));assert(a.children.some(x=>x.className==='answer-exports'));
root=new Node('div');ctx.render('質問',{message:'条件を指定してください'});assert.equal(root.children[0].children[1].textContent,'条件を指定してください');assert.match(root.children[0].children[2].textContent,/SQLで確認された結果はありません/);
console.log('Answer UI: 5 scenarios passed');

assert.match(source, /<option value="scroll" selected>横スクロール<\/option>/);
assert.equal(find(a,"answer-tools").children[0].textContent,"AIによる説明");
assert(!source.includes("AIによる説明（未検証）"));
console.log("Default display and AI heading: passed");

root=new Node('div');const t1={table:'t1',upload_id:'a',file:'a.xlsx',sheet:'Results'},t2={table:'t2',upload_id:'b',file:'b.xlsx',sheet:'Results'};ctx.render('質問',{result:{id:'r',rows:[[60]],columns:['人数'],sql:'SELECT 1',scope:{mode:'all',tables:[t1,t2]},sources:[t1]}});let scope=find(root.children[0],'answer-scope');assert.match(scope.children[0].textContent,/2ファイル・2テーブル/);assert(scope.children.some(n=>n.textContent.includes('a.xlsx / Results')));assert(scope.children.some(n=>n.textContent.includes('1 / 2')));console.log('Answer scope UI: passed');
