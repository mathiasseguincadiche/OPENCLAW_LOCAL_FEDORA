"""Invoke the managed helpers through the pinned native OpenClaw plugin registry."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from clawfedora import session_projects
from clawfedora.agent_tools import TOOL_ROLES
from clawfedora.agents import deploy_workspaces
from clawfedora.core_config import root_contract
from clawfedora.openclaw_config import build_openclaw_patch
from clawfedora.project_intake import create_project

repo = Path(__file__).resolve().parents[2]
cli = shutil.which("openclaw")
if not cli:
    raise SystemExit("Pinned OpenClaw CLI required")
package = Path(cli).resolve().parent
expected = str(root_contract(repo, "runtime_versions.yaml")["openclaw"]["version"])
if json.loads((package / "package.json").read_text())["version"] != expected:
    raise SystemExit("OpenClaw package version differs from the contract")
with tempfile.TemporaryDirectory(prefix="clawfedora-native-tools-") as temporary:
    runtime = Path(temporary)
    deploy_workspaces(repo, runtime)
    brief = runtime / "native-change.md"
    brief.write_text("Vérifier la lecture native du dossier de changement.", encoding="utf-8")
    project = create_project(
        repo, runtime, "native-change", "Projet natif changement", intake_items=[brief],
    )
    session_projects.handle(runtime, repo, {
        "agent": "chef-operations",
        "session_key": "agent:chef-operations:native-change",
        "session_id": "session-0001",
        "op": "projet",
        "args": project.name,
        "origin": {"fork": None, "blank": True},
    })
    toolkit = runtime / "runtime/extensions/clawfedora-toolkit"
    shutil.copytree(repo / "plugins/clawfedora-toolkit", toolkit)
    toolkit.chmod(0o750)
    for asset in toolkit.iterdir():
        asset.chmod(0o640)
    (runtime / "runtime/venv").symlink_to(Path(sys.prefix))
    config = build_openclaw_patch(repo, runtime)
    config["plugins"]["allow"] = ["clawfedora-toolkit"]
    script = runtime / "check.mjs"
    script.write_text(
        "import {loadOpenClawPlugins} from "
        + json.dumps((package / "dist/plugins/loader.js").as_uri())
        + ";\nconst config="
        + json.dumps(config)
        + ";\nconst runtime="
        + json.dumps(str(runtime))
        + ";\nconst expectedTools="
        + json.dumps(sorted(TOOL_ROLES))
        + ";\nconst expectedCommands="
        + json.dumps(sorted([
            "projets", "projet", "reprise", "etat", "creer", "importer", "analyser",
            "questions", "repondre", "planifier", "valider", "approuver", "lancer", "pause",
            "pratique", "auditer", "relire", "modifier", "livrer", "sources", "joindre",
            "chercher", "garder", "propositions", "voir", "accepter", "refuser", "livrables",
            "fichiers", "depot", "page", "capacites", "changement",
        ]))
        + ";\n"
        + """
const registry=await loadOpenClawPlugins({config,onlyPluginIds:['clawfedora-toolkit'],
 activate:false,cache:false,throwOnLoadError:true});
const commands=registry.commands.filter(entry=>entry.pluginId==='clawfedora-toolkit')
 .map(entry=>entry.command);
const commandNames=commands.map(command=>command.name).sort();
if(JSON.stringify(commandNames)!==JSON.stringify(expectedCommands))
 throw new Error('Native command registration differs: '+JSON.stringify(commandNames));
for(const command of commands) {
 if(command.requireAuth!==true || command.acceptsArgs!==true ||
    !Array.isArray(command.requiredScopes) || command.requiredScopes.length!==1 ||
    typeof command.handler!=='function')
  throw new Error('Native command authorization contract differs: '+command.name);
}
const changeCommand=commands.find(command=>command.name==='changement');
if(changeCommand.requiredScopes[0]!=='operator.sessions.read')
 throw new Error('Native /changement read scope differs');
const refused=await changeCommand.handler({args:'etat',gatewayClientScopes:[]});
if(!refused.text?.startsWith('Commande réservée'))
 throw new Error('Native /changement accepted a caller without operator scope');
const nativeContext={agentId:'chef-operations',sessionKey:'agent:chef-operations:native-change',
 sessionId:'session-0001',workspaceDir:runtime+'/workspaces/chef-operations',
 gatewayClientScopes:['operator.read']};
const changeStatus=await changeCommand.handler({...nativeContext,args:'etat'});
if(!changeStatus.text?.includes('Projet : native-change') ||
   !changeStatus.text.includes('Aucun dossier de changement'))
 throw new Error('Native /changement read display differs: '+changeStatus.text);
const changeList=await changeCommand.handler({...nativeContext,args:'liste'});
if(!changeList.text?.includes('Page 1 · 0 conséquence(s) au total'))
 throw new Error('Native /changement list display differs: '+changeList.text);
const writeRefused=await changeCommand.handler({...nativeContext,
 args:'decider chg-2026-01-01-native i-01 VERIFIE Relu'});
if(!writeRefused.text?.startsWith('Commande réservée'))
 throw new Error('Native /changement write gate accepted a read-only scope');
console.log('NATIVE_COMMAND_REGISTRATION=PASS count='+commands.length+' changement=read');
console.log('NATIVE_CHANGE_READ=PASS status=list write_gate=refused');
const registered=registry.tools.flatMap(tool=>tool.names).sort();
if(JSON.stringify(registered)!==JSON.stringify(expectedTools))
 throw new Error('Native tool registration differs from Python contract');
for (const [name,role,params] of [
 ['clawfedora_artifact','redacteur-pedagogique',{format:'markdown',
  content:'# Guide\\n\\nUne étape.\\n',
  exports:['pdf','docx','odt','txt']}],
 ['clawfedora_outline','ingenieur-devops',{kind:'runbook',title:'Sauvegarde'}],
 ['clawfedora_diagram','architecte-solutions',{nodes:['Atelier','Ollama'],edges:[[0,1]]}],
 ['clawfedora_drawio_catalog','architecte-solutions',
  {operation:'search',query:'routeur'}],
 ['clawfedora_check','auditeur-qualite',{format:'yaml',content:'server: 127.0.0.1'}],
 ['clawfedora_search','expert-recherche',{query:'OPS'}],
 ['clawfedora_lint','redacteur-pedagogique',{format:'markdown',content:'# Guide\\n\\nUne étape.\\n'}],
 ['clawfedora_lab_request','ingenieur-devops',{validator:'shellcheck',
  files:['deliverables/test/run.sh'],expected:'Syntaxe correcte'}],
 ['clawfedora_doc_links','redacteur-pedagogique',{scope:'.',document:'guide.md',content:'# Guide'}],
 ['clawfedora_doc_review','redacteur-pedagogique',{kind:'readme',content:'# Guide'}],
 ['clawfedora_impact','ingenieur-devops',{scope:'.',changed_paths:['README.md']}],
 ['clawfedora_impact','ingenieur-devops',{scope:'.',base_scope:'.'}],
 ['clawfedora_tool_status','chef-operations',{}],
 ['clawfedora_ci_report','chef-operations',{format:'ci-checks',content:JSON.stringify({checks:[{tool:'restore',exit_code:0}]})}],
]) {
 const entry=registry.tools.find(x=>x.names.includes(name));
 const tool=entry.factory({agentId:role,workspaceDir:runtime+'/workspaces/'+role});
 if(!tool) throw new Error('Missing factory '+name);
 const result=await tool.execute('verification',params);
 if(!result.content?.[0]?.text) throw new Error('Missing result '+name);
 if(name==='clawfedora_artifact') {
  const value=JSON.parse(result.content[0].text);
  if(!value.references?.odt?.startsWith('@tool-file:'))
   throw new Error('Missing managed ODT export reference');
 }
 if(name==='clawfedora_drawio_catalog') {
  const value=JSON.parse(result.content[0].text);
  if(value.state!=='CATALOG_NOT_PREPARED' || value.activation!=='NOT_AUTHORIZED')
   throw new Error('Missing explicit catalogue fallback');
 }
 if(name==='clawfedora_diagram') {
  const value=JSON.parse(result.content[0].text);
  if(!value.drawio_reference?.startsWith('@tool-drawio:') ||
     !value.svg_reference?.startsWith('@tool-svg:'))
   throw new Error('Missing editable diagram references');
 }
 console.log('NATIVE_TOOL=PASS name='+name);
}
const browserProposal=registry.tools.find(x=>x.names.includes('clawfedora_browser_proposal'));
if(!browserProposal) throw new Error('Browser proposal unavailable');
for (const role of ['ingenieur-devops','auditeur-qualite']) {
 const tool=browserProposal.factory({agentId:role,workspaceDir:runtime+'/workspaces/'+role});
 if(!tool) throw new Error('Browser proposal missing for '+role);
 const result=await tool.execute('verification',{scenario:'navigation'});
 const value=JSON.parse(result.content[0].text);
 if(value.status!=='PROPOSED' || value.operator_approval_required!==true ||
    !/^[a-f0-9]{64}$/.test(value.proposal_sha256) ||
    'session' in value || 'approval_sha256' in value)
  throw new Error('Browser proposal escaped its read-only handoff');
 try {
  await tool.execute('verification',{scenario:'navigation',url:'https://outside.invalid/'});
  throw new Error('Browser proposal accepted an unauthorized URL');
 } catch(error) {
  if(!String(error).includes('seul le nom')) throw error;
 }
 try {
  await tool.execute('verification',{scope:'projects/example/task/session',operation:'observe'});
  throw new Error('Browser observation accepted without local task approval');
 } catch(error) {
  if(!String(error).includes('locale active')) throw error;
 }
 console.log('NATIVE_BROWSER_PROPOSAL=PASS role='+role);
}
if(browserProposal.factory({agentId:'chef-operations',
 workspaceDir:runtime+'/workspaces/chef-operations'})!==null)
 throw new Error('Browser proposal exposed to an unauthorized role');
const studio=registry.tools.find(x=>x.names.includes('clawfedora_notion_studio_check'));
if(!studio?.factory({agentId:'redacteur-pedagogique',
 workspaceDir:runtime+'/workspaces/redacteur-pedagogique'}))
 throw new Error('Notion studio check unavailable');
if(studio.factory({agentId:'ingenieur-devops',
 workspaceDir:runtime+'/workspaces/ingenieur-devops'})!==null)
 throw new Error('Notion studio check exposed outside editorial roles');
const inventory=registry.tools.find(x=>x.names.includes('clawfedora_notion_inventory'));
if(!inventory?.factory({agentId:'expert-recherche',
 workspaceDir:runtime+'/workspaces/expert-recherche'}))
 throw new Error('Notion inventory unavailable');
const notionAudit=registry.tools.find(x=>x.names.includes('clawfedora_notion_audit'));
const auditRole='auditeur-qualite';
const auditTool=notionAudit?.factory({agentId:auditRole,
 workspaceDir:runtime+'/workspaces/'+auditRole});
if(!auditTool || notionAudit.factory({agentId:'expert-recherche',
 workspaceDir:runtime+'/workspaces/expert-recherche'})!==null)
 throw new Error('Notion audit role isolation failed');
for (const [operation,expected] of [['plan','Plan réservé'],['inventory','locale active']]) {
 try {
  await auditTool.execute('verification',{scope:'projects/example/task/session',operation});
  throw new Error('Notion audit accepted an unauthorized call');
 } catch(error) {
  if(!String(error).includes(expected)) throw error;
 }
}
const githubAudit=registry.tools.find(x=>x.names.includes('clawfedora_github_audit'));
const githubTool=githubAudit?.factory({agentId:auditRole,
 workspaceDir:runtime+'/workspaces/'+auditRole});
if(!githubTool || githubAudit.factory({agentId:'expert-recherche',
 workspaceDir:runtime+'/workspaces/expert-recherche'})!==null)
 throw new Error('GitHub audit role isolation failed');
try {
 await githubTool.execute('verification',{
  scope:'projects/example/task/session',operation:'inventory'});
 throw new Error('GitHub audit accepted an unauthorized call');
} catch(error) {
 if(!String(error).includes('locale active')) throw error;
}
const iterator=registry.tools.find(x=>x.names.includes('clawfedora_sandbox_iterate'));
if(!iterator || !iterator.factory({agentId:'ingenieur-devops',
 workspaceDir:runtime+'/workspaces/ingenieur-devops'}))
 throw new Error('DevOps edit-test helper unavailable');
if(iterator.factory({agentId:'chef-operations',
 workspaceDir:runtime+'/workspaces/chef-operations'})!==null)
 throw new Error('DevOps edit-test exposed to another agent');
const sandbox=registry.tools.find(x=>x.names.includes('clawfedora_sandbox_validate'));
if(!sandbox || !sandbox.factory({agentId:'ingenieur-devops',
 workspaceDir:runtime+'/workspaces/ingenieur-devops'}))
 throw new Error('DevOps sandbox helper unavailable');
if(sandbox.factory({agentId:'chef-operations',
 workspaceDir:runtime+'/workspaces/chef-operations'})!==null)
 throw new Error('DevOps sandbox tool exposed to another agent');
const entry=registry.tools.find(x=>x.names.includes('clawfedora_diagram'));
if(entry.factory({agentId:'chef-operations',workspaceDir:runtime+'/workspaces/chef-operations'})!==null)
 throw new Error('Role isolation failed');
console.log('NATIVE_ROLE_ISOLATION=PASS');
"""
    )
    result = subprocess.run(
        ["node", str(script)],
        env={
            **os.environ,
            "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime),
            "OPENCLAW_STATE_DIR": str(runtime / "state"),
        },
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if result.returncode:
        raise SystemExit(result.stderr[-3000:] + result.stdout[-3000:])
    print(result.stdout.strip())
