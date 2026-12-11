"""New-run startup ordering through the actual browser module, without creating a paid run."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('node'), 'browser module ordering requires Node')
class StartBrowser(unittest.TestCase):
    def test_interactive_submits_an_existing_workspace_without_automated_fields(self):
        source = Path(__file__).resolve().parents[2] / 'app/interfaces/workbench/static/start.js'
        script = r'''
import fs from 'node:fs';
import assert from 'node:assert/strict';
const nodes = new Map(), sent = [];
const get = id => {
  if (!nodes.has(id)) nodes.set(id, {value:'', dataset:{}, addEventListener(){}});
  return nodes.get(id);
};
globalThis.location = {hash:'#new'};
globalThis.fixture = { get, api: async (path, body) => {
  assert.equal(path, '/api/runs');
  sent.push(body);
  return {run_id:'interactive-fixture'};
}};
const source = fs.readFileSync(process.argv[1], 'utf8')
  .replace(/import \{ api \} from "\.\/api.js";/, 'const api=globalThis.fixture.api;')
  .replace(/import \{[^}]+\} from "\.\/ui.js";/, 'const $=globalThis.fixture.get, report=()=>{}, wrote=()=>{};')
  .replace(/import \{[^}]+\} from "\.\/picker.js";/, 'const sourceChoice=()=>()=>"team/repo";');
await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'));
get('start-mode').value='interactive';
get('start-mode').onchange();
assert.equal(get('start-task').disabled, true);
assert.equal(get('start-session-options').hidden, false);
get('start-workspace').value='/existing/worktree';
get('start-session-title').value='Investigate parser';
await get('start').onsubmit({preventDefault(){}, submitter:{}});
assert.equal(sent.length, 1);
const {request_id, ...body} = sent[0];
assert.match(request_id, /^[0-9a-f]{32}$/);
assert.deepEqual(body, {repo:'team/repo', workspace:'/existing/worktree', title:'Investigate parser', mode:'interactive'});
assert.equal(location.hash, '#run=interactive-fixture');
'''
        result = subprocess.run(['node', '--input-type=module', '-e', script, str(source)],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_start_uses_one_submission_snapshot_and_preserves_later_edits(self):
        source = Path(__file__).resolve().parents[2] / 'app/interfaces/workbench/static/start.js'
        script = r'''
import fs from 'node:fs';
import assert from 'node:assert/strict';
const nodes=new Map();
const get=id=>{if(!nodes.has(id))nodes.set(id,{value:'',textContent:'',disabled:false,checked:false,
  addEventListener(){},querySelector(){return {};},options:[],replaceChildren(){this.options=[];},
  append(option){this.options.push(option);}});return nodes.get(id);};
let repo='first-repo',release,previewed=false;const sent=[];
globalThis.location={hash:'#new'};
globalThis.fixture={get,chosen:()=>repo,api:async(path,body)=>{
  if(path==='/api/runs'){sent.push(body);return {run_id:'started-run'};}
  assert.equal(path,'/api/landing?repo=first-repo');
  if(!previewed){previewed=true;return {version:1,branch:'main',identity_ready:true,choices:[{branch:'main',remote:null}]};}
  return await new Promise(resolve=>{release=()=>resolve({version:1,choices:[]});});
}};
const source=fs.readFileSync(process.argv[1],'utf8')
  .replace(/import \{ api \} from "\.\/api.js";/,'const api=globalThis.fixture.api;')
  .replace(/import \{[^}]+\} from "\.\/ui.js";/,
    'const $=globalThis.fixture.get,el=()=>({}),listedFlowName=(_,name)=>name,report=()=>{},sayRefused=()=>{},score=()=>{},showReading=()=>{},wrote=()=>{};')
  .replace(/import \{[^}]+\} from "\.\/picker.js";/,
    'const sourceChoice=()=>globalThis.fixture.chosen,reposRead=async()=>{};');
await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
await get('start-landing-retry').onclick();
get('start-task').value='First task';get('start-name').value='first-name';get('start-flow').value='engineer-code';
get('start-auto').checked=false;
const button={disabled:false};const started=get('start').onsubmit({preventDefault(){},submitter:button});
assert.equal(typeof release,'function');
repo='second-repo';get('start-task').value='Second task';get('start-name').value='second-name';
get('start-flow').value='architect-research';get('start-auto').checked=true;
get('start-destination').value=JSON.stringify({branch:'release',remote:'origin'});
release();await started;
assert.deepEqual(sent,[{repo:'first-repo',task:'First task',short_name:'first-name',flow:'engineer-code',
  auto_proceed:false,merge_preference:{branch:'main',remote:null}}]);
assert.equal(get('start-task').value,'Second task');assert.equal(get('start-name').value,'second-name');
assert.equal(location.hash,'#new','an edited form must not be replaced by the earlier run');
assert.equal(button.disabled,false);
'''
        result = subprocess.run(['node', '--input-type=module', '-e', script, str(source)],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_landing_preview_waits_for_the_list_and_refuses_a_stale_repository(self):
        source = Path(__file__).resolve().parents[2] / 'app/interfaces/workbench/static/start.js'
        script = r'''
import fs from 'node:fs';
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
globalThis.document={getElementById:()=>({addEventListener(){}})};
const ui=new URL('./ui.js',pathToFileURL(process.argv[1]));
const {listedFlowName}=await import('data:text/javascript;base64,'+fs.readFileSync(ui).toString('base64'));
const nodes = new Map();
const get = id => {
  if (!nodes.has(id)) nodes.set(id, {value:'',textContent:'',hidden:false,addEventListener(){},focus(){},
    options:[],replaceChildren(...children){this.children=children;this.options=children;},append(child){this.options.push(child);},querySelector(){return {};}});
  return nodes.get(id);
};
let chosen = null, release, calls = 0, fail = false, defaultFlow = 'engineer-code';
const submitted = [], dialogs = [];
const ready = new Promise(resolve => {release=()=>{chosen='example';resolve();};});
globalThis.location = {hash:'#new'};
globalThis.fixture = {get, ready, dialogs, listedFlowName, chosen:()=>chosen, api:async (path, body) => {
  if(path==='/api/flows') return {default:defaultFlow,flows:[
    {name:'architect-plan',aliases:['architect-auto'],steps:['architect:research','you:merge']},
    {name:'engineer-plan',aliases:['engineer-code'],steps:['engineer:plan','architect:assess','you:approve']}]};
  if(path==='/api/runs') { submitted.push(body); return {run_id:'new-run'}; }
  assert.ok(['/api/landing?repo=example','/api/landing?repo=other'].includes(path),path);
  calls++;
  if(fail) throw Error('the selected path is not a git repository');
  const branch = path.endsWith('=other') ? 'develop' : 'main';
  return {version:1,branch,remote:null,identity_ready:true,choices:[{branch,remote:null},{branch:'release',remote:null}]};
}};
let source = fs.readFileSync(process.argv[1], 'utf8');
source=source.replace(/import \{ api \} from "\.\/api.js";/,
  'const api=globalThis.fixture.api;');
source=source.replace(/import \{[^}]+\} from "\.\/ui.js";/,
  'const {get:$,listedFlowName}=globalThis.fixture, el=()=>({}), report=()=>{},sayRefused=details=>globalThis.fixture.dialogs.push(details),score=()=>{},showReading=(id,pending)=>{$(id).hidden=!pending;},wrote=()=>{};');
source=source.replace(/import \{ pickSkills \} from "\.\/skills.js";/,'const pickSkills=()=>{};');
source=source.replace(/import \{[^}]+\} from "\.\/picker.js";/,
  'const sourceChoice=()=>globalThis.fixture.chosen,reposRead=()=>globalThis.fixture.ready;');
const module=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const reading=module.reloadFlows();
await Promise.resolve();
assert.equal(calls,0,'preview must not guess while the initial repository is unavailable');
assert.equal(get('start-reading').hidden,false,'show progress while repositories are pending');
release();
await reading;
assert.equal(get('start-reading').hidden,true,'hide progress only after startup reads finish');
assert.equal(calls,1,'the first real repository must refresh its landing without operator interaction');
assert.match(get('start-landing').textContent,/Work starts from: main \(local base\)/);
assert.equal(get('start-flow').value,'engineer-plan','a saved former name selects the renamed flow');
get('start-task').value='Preserve this complete task';
get('start-name').value='work-name';
get('start-destination').value=JSON.stringify({branch:'release',remote:null});
fail=true;
await get('start-landing-retry').onclick();
assert.match(get('start-landing').textContent,/Refresh destinations/);
assert.equal(get('start-destination').disabled,true);
const submit=()=>get('start').onsubmit({preventDefault(){},submitter:{disabled:false}});
await submit();
assert.equal(submitted.length,0);
assert.equal(dialogs[0].title,'The run was not started');
assert.match(dialogs[0].reason,/not a git repository/);
fail=false;
await get('start-landing-retry').onclick();
assert.equal(get('start-task').value,'Preserve this complete task');
assert.equal(get('start-name').value,'work-name');
assert.equal(JSON.parse(get('start-destination').value).branch,'release');
assert.equal(calls,3);
await submit();
assert.equal(submitted.length,1);
assert.equal(submitted[0].merge_preference.branch,'release');

// Reloading the repository menu can change its selection without firing a change event.
chosen='other';
location.hash='#new';
get('start-task').value='Keep this second draft';
get('start-name').value='another-run';
const reads = calls;
await submit();
assert.equal(submitted.length,1,'a shared branch name is insufficient to reuse another repository’s preview');
assert.equal(calls,reads);
assert.equal(dialogs.at(-1).title,'The run was not started');
assert.match(dialogs.at(-1).reason,/Refresh destinations/);
assert.equal(get('start-task').value,'Keep this second draft');
assert.equal(get('start-name').value,'another-run');
await get('start-landing-retry').onclick();
await submit();
assert.equal(submitted.length,2);
assert.equal(submitted[1].repo,'other');
assert.deepEqual(submitted[1].merge_preference,{branch:'develop',remote:null});

defaultFlow=null;
location.hash='#new';
await module.reloadFlows();
const flow=get('start-flow');
assert.equal(flow.options[0].value,'');
assert.equal(flow.options[0].disabled,true);
await submit();
assert.equal(submitted.length,2,'a Workbench start must choose a named flow');
flow.value='architect-plan';
flow.onchange();
assert.equal(get('start-approval-options').hidden,true);
await submit();
assert.equal(submitted[2].flow,'architect-plan');
flow.value='engineer-plan';
flow.onchange();
assert.equal(get('start-approval-options').hidden,false);
location.hash='#run=interactive-fixture';
const readsOnNew=calls;
await module.reloadFlows();
assert.equal(calls,readsOnNew,'a run page must never resolve an automated Merge destination');
'''
        result = subprocess.run(['node', '--input-type=module', '-e', script, str(source)],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
