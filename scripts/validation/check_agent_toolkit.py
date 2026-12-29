"""Invoke the managed helpers through the pinned native OpenClaw plugin registry."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from clawfedora import change_dossier, github_refresh, session_projects, source_connectors
from clawfedora.agent_tools import TOOL_ROLES
from clawfedora.agents import deploy_workspaces
from clawfedora.core_config import root_contract
from clawfedora.openclaw_config import build_openclaw_patch
from clawfedora.project_common import aggregate_records, read_json, sha256_file, write_json
from clawfedora.project_intake import create_project

REPOSITORY = "example/synthetic"
COMMITS = {
    "a" * 40: {"VERSION": "16", "README.md": "PostgreSQL 16 selon `VERSION`."},
    "b" * 40: {"VERSION": "17", "README.md": "PostgreSQL 16 selon `VERSION`."},
    "c" * 40: {"VERSION": "17", "README.md": "PostgreSQL 16 selon `VERSION`.",
               "docs/externe.md": "Page revenue"},
}
CHANGE_MAP = {
    "schema": 1,
    "checks": [{"id": "externe", "kind": "review", "when": ["VERSION"],
                "review": ["docs/externe.md"]}],
    "delivery_paths": {"deliverables/VERSION": "VERSION"},
}


def synthetic_download(dest: Path, repo: str, commit: str) -> dict[str, object]:
    """The only simulated part of these journeys: no GitHub, no network."""
    for name, content in COMMITS[commit].items():
        (dest / name).parent.mkdir(parents=True, exist_ok=True)
        (dest / name).write_text(content, encoding="utf-8")
    absent = [] if "docs/externe.md" in COMMITS[commit] else [
        {"path": "docs/externe.md", "reason": "source injoignable"}]
    return {"provider": "github", "repository": repo, "commit": commit, "read_only": True,
            "file_count": len(COMMITS[commit]), "skipped": len(absent), "excluded_files": absent,
            "captured_at": "2027-01-01T00:00:00Z"}


def record_commit(runtime: Path, project: Path, commit: str, *, analysed: bool = True) -> None:
    """A refresh a person approved; not analysed: the process stopped just after the ledger."""
    automatic = change_dossier.refresh_analysis_safely
    if not analysed:
        change_dossier.refresh_analysis_safely = lambda *_args: {}
    try:
        preview = github_refresh.refresh(runtime, project.name, REPOSITORY, commit)
        github_refresh.refresh(runtime, project.name, REPOSITORY, commit,
                               approve=preview["approve_sha256"], apply=True)
    finally:
        change_dossier.refresh_analysis_safely = automatic


def linked_project(repo: Path, runtime: Path, brief: Path, name: str) -> Path:
    project = create_project(repo, runtime, name, f"Projet {name}", intake_items=[brief])
    source_connectors.import_snapshot(repo, runtime, name, github=REPOSITORY, commit="a" * 40)
    write_json(project / change_dossier.MAP, CHANGE_MAP)
    bind(repo, runtime, name)
    return project


def bind(repo: Path, runtime: Path, name: str) -> None:
    session_projects.handle(runtime, repo, {
        "agent": "chef-operations", "session_key": f"agent:chef-operations:{name}",
        "session_id": "session-0001", "op": "projet", "args": name,
        "origin": {"fork": None, "blank": True},
    })


def change_journeys(repo: Path, runtime: Path, brief: Path) -> dict[str, str]:
    """Two projects with the same files and line numbers, and one validated delivery."""
    source_connectors._github_snapshot = synthetic_download
    found = {}
    for name in ("native-one", "native-two"):
        project = linked_project(repo, runtime, brief, name)
        record_commit(runtime, project, "b" * 40)
        found[name] = change_dossier.list_dossiers(project)[0]["id"]
    record_commit(runtime, runtime / "projects/native-one", "c" * 40, analysed=False)
    project = linked_project(repo, runtime, brief, "native-delivery")
    delivered = project / "deliverables/VERSION"
    delivered.parent.mkdir(exist_ok=True)
    delivered.write_text("17", encoding="utf-8")
    records = [{"path": "deliverables/VERSION", "sha256": sha256_file(delivered), "size": 2}]
    write_json(project / "deliverables/package_manifest.json", {
        "schema_version": "1.0.0", "files": records,
        "aggregate_sha256": aggregate_records(records),
    })
    change_dossier.prepare_delivery(repo, project)
    write_json(project / "project.json", read_json(project / "project.json") | {
        "status": "COMPLETE"})
    return found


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
    bind(repo, runtime, project.name)
    journeys = change_journeys(repo, runtime, brief)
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
        + ";\nconst journeys="
        + json.dumps(journeys)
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
// Scenarios 31, 56, 61 and 74: real registry, real helper process, no model, no network.
const change=async (project,args,write=false)=>(await changeCommand.handler({...nativeContext,
 sessionKey:'agent:chef-operations:'+project,
 gatewayClientScopes:[write?'operator.write':'operator.read'],args})).text;
const expectText=(label,text,wanted,unwanted=[])=>{
 for(const part of wanted) if(!text?.includes(part))
  throw new Error('Native change journey '+label+' lacks "'+part+'": '+text);
 for(const part of unwanted) if(text.includes(part))
  throw new Error('Native change journey '+label+' shows "'+part+'": '+text);
};
const one=journeys['native-one'], two=journeys['native-two'];
const lines=(await change('native-one','liste')).split('\\n');
const line=(name)=>lines.find(text=>text.endsWith(name)).split(' ')[2];
const readme=line('README.md'), external=line('docs/externe.md');
expectText('74 detail',await change('native-one','detail '+one+' '+readme),
 ['1. Changement analysé','2. Pourquoi','3. Preuves','4. Décision enregistrée : aucune',
  '5. Limites','6. Vérification'],['{']);
expectText('31 decision',await change('native-one',
 'decider '+one+' '+readme+" VERIFIE Relu aujourd'hui, l'un seulement",true),['enregistrée']);
expectText('31 other project',await change('native-two','detail '+two+' '+readme),
 ['État : A_EXAMINER','4. Décision enregistrée : aucune'],['seulement']);
expectText('31 foreign dossier',await change('native-two','etat'),[two,'native-two'],['native-one']);
expectText('56 reserve',await change('native-one',
 'decider '+one+' '+external+' ACCEPTE_NON_VERIFIE Page injoignable',true),['enregistrée']);
expectText('56 closure',await change('native-one','clore '+one+' avec-reserves Fini',true),
 ['REFERENCE_NON_ANALYSEE']);
expectText('56 return',await change('native-one','reprendre',true),['A_EXAMINER=1','VERIFIE=1']);
expectText('56 line',await change('native-one','detail '+one+' '+external),
 ['État : A_EXAMINER','Page injoignable','Décision périmée','disponibilité']);
expectText('61 delivery',await change('native-delivery','reprendre',true),
 ['État global : OUVERT','Livraison validée','Conséquences repérées : 2']);
console.log('NATIVE_CHANGE_JOURNEYS=PASS scenarios=31,56,61,74 delivery=prepared network=none');
// G11-3: from a chosen line to an update mission, typed by a person, still without any model.
for(const words of ['mission '+two+' '+readme,'audit '+two,'abandonner-mission '+two+' m raison',
 'trancher '+two+' '+readme+' garder Voulu','destination '+two+' '+readme+' 1 refuser Non'])
 if(!(await change('native-two',words))?.startsWith('Commande réservée'))
  throw new Error('Native mission write gate accepted a read-only scope: '+words);
expectText('mission choice',await change('native-two',
 'decider '+two+' '+readme+' A_ACTUALISER Version',true),['enregistrée']);
const offer=await change('native-two','mission '+two+' '+readme,true);
expectText('mission preview',offer,['Aucun document existant ne sera remplacé','README.md']);
expectText('mission not created',await change('native-two','missions'),['Aucune mission']);
const code=/\\/approuver (mission [A-Z0-9]{4})/u.exec(offer)?.[1];
const approve=commands.find(command=>command.name==='approuver');
const approving={...nativeContext,sessionKey:'agent:chef-operations:native-two',
 gatewayClientScopes:['operator.write'],args:code};
expectText('mission approved',(await approve.handler(approving)).text,
 ['Mission créée','/projet maj-']);
if((await approve.handler(approving)).text.includes('Mission créée'))
 throw new Error('Native mission code accepted twice');
expectText('mission listed',await change('native-two','missions'),['Mission `maj-',readme]);
expectText('mission isolated',await change('native-one','missions'),['Aucune mission']);
console.log('NATIVE_UPDATE_MISSION=PASS code=single-use generation=none network=none');
// G11-4A: destinations and divergences are read by anyone here, decided by a person only.
expectText('destinations',await change('native-two','destinations '+two+' '+readme),
 ['README.md','A_ACTUALISER',"pas d'une surveillance"]);
expectText('divergence',await change('native-one','divergence '+one+' '+readme),
 ["Rien n'est fusionné",'`besoin`','`technique`']);
expectText('need noted',await change('native-one',
 'trancher '+one+' '+readme+' besoin Un port en plus',true),['sans rien modifier']);
console.log('NATIVE_DESTINATIONS=PASS read=offline decision=person network=none');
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
