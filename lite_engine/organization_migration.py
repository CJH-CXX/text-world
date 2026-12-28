"""Versioned, explicitly confirmed archive-to-live organization migration.
A historical membership is not a new join, recruitment, loyalty, or grant.
Original root and role claims remain unchanged; only actual named selected
members become operational members through an audited append-only event.
"""
from copy import deepcopy
from hashlib import sha256
import json,re
from engine import civilization

EVENT='civ_org_migration';LEGACY_VERSION='TW-org-migration-1';VERSION='TW-org-migration-2'
class MigrationError(ValueError):pass
def need(ok,msg):
    if not ok:raise MigrationError(msg)
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(x):return sha256(canonical(x).encode()).hexdigest()
def _source(root,actor):
    from portable_engine import portable
    ext=(root.get('textworld_genesis') or {}).get('portable_world')
    need(actor=='a' and isinstance(ext,dict),'only actual imported player can migrate original organization')
    portable.verify_root_extension(ext);p=ext['portable']
    need(p['player'].get('id')=='a' and p['extensions'].get('original_kind')=='external_json' and p['metadata'].get('provenance')=='user_imported','only verified original structured archive; no model-inferred memberships')
    return ext,p
def _valid_founder(role,name):
    # Explicit same-organization leadership. Ambiguous/negative/previous
    # roles do not establish current authority.
    return isinstance(role,str) and name in role and any(x in role for x in ('宗主','掌门','领袖')) and not role.startswith(('原','前','代')) and not any(x in role for x in ('前任','曾任','候选','尚未','拟任','代任','已离任','前宗主','原宗主'))
# Only explicit current status, never generation number, age, role title,
# missing position alone, rumors/negation, or free-text inference.
_DEATH_WORDS=('坐化','去世','逝世','身故','死亡','陨落','故去')
_NUM={'一':1,'二':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9}
_MONTH=r'(?:1[0-2]|[1-9]|十二|十一|十|[一二三四五六七八九])'
_DAY=r'(?:3[01]|[12][0-9]|[1-9]|初[一二三四五六七八九十]|三十一|三十|二十[一二三四五六七八九]?|廿[一二三四五六七八九]?|十[一二三四五六七八九]?|[一二三四五六七八九])'
_DATE=rf'(?P<month>{_MONTH})月(?P<day>{_DAY})(?:日)?(?![0-9一二三四五六七八九十廿初])'
def _number(x):
    if x.isdigit():return int(x)
    x=x.removeprefix('初').replace('廿','二十')
    if '十' in x:
        a,b=x.split('十');return (1 if not a else _NUM[a])*10+(_NUM[b] if b else 0)
    return _NUM.get(x,0)
def _deceased(profile,p):
    st=(profile.get('attributes') or {}).get('status')
    current=p.get('current_state',{});date=current.get('date')
    # Avoid silently choosing one side of contradictory present-scene
    # evidence. An archive-only deceased actor remains preserved.
    if (not isinstance(st,str) or profile.get('position_status')!='unknown' or profile.get('id') in current.get('scene_actor_ids',[]) or (profile.get('attributes') or {}).get('current_dialogue')):return None
    val=st.strip().rstrip('。')
    words='|'.join(_DEATH_WORDS)
    known=val in {'已故','已逝','已亡','已经去世','已经死亡'} or re.fullmatch(rf'(?:已)?(?:{words})',val) is not None
    if not known:
        # Date-qualified death status is trusted only if its clear month/day
        # has already occurred in the current archive's SAME month. No
        # calendar conversion, cross-year assumption or generation inference.
        hit=re.fullmatch(rf'{_DATE}[，, ]*(?:已)?(?:{words})',val)
        dates=list(re.finditer(_DATE,date)) if isinstance(date,str) else []
        if hit and len(dates)==1:
            now=dates[0];m,d=_number(hit['month']),_number(hit['day']);nm,nd=_number(now['month']),_number(now['day'])
            known=1<=m<=12 and m==nm and 1<=d<nd<=31
    if not known:return None
    return {'archived_reason':'explicit_deceased_status','status_evidence':st,
            'status_source_path':str(profile.get('source_path',''))+'/status','current_source_date':date,
            'position_status':'unknown'}
def _rows(p,org,actors,version=VERSION):

    rows=[];historical=[];seen=set()
    profile={'a':p['player']}
    profile.update({x['id']:x for x in p['characters']})
    for r in org.get('registered_members',[]):
        aid=r.get('actor');role=r.get('role');path=r.get('source_path')
        if not isinstance(aid,str) or aid not in actors or aid not in profile or aid in seen:continue
        if r.get('membership_state')!='explicit_role' or not isinstance(role,str) or profile[aid].get('role')!=role or not isinstance(path,str):continue
        if not role.strip() or len(role)>240 or any(ord(c)<32 for c in role):continue
        if any(x in role for x in ('尚未','拟任','候选','曾任','已离任','前任','前弟子','原弟子','前长老','原长老','已离宗','退出宗门','叛出')):continue
        seen.add(aid)
        row={'actor':aid,'name':actors[aid]['name'],'source_role':role,'source_path':path,
            'association':'explicit_same_organization' if org['name'] in role else 'source_role_requires_user_confirmation'}
        evidence=_deceased(profile[aid],p) if version==VERSION else None
        if evidence:historical.append({**row,**evidence})
        else:rows.append(row)
    return rows,historical
def _inspect(state,root,actor,version=VERSION):
    ext,p=_source(root,actor);out=[]
    w=state.get('world') or {};c=state.get('civilization') or {}
    for org in p['organizations']:
        gid=org['id'];rows,historical=_rows(p,org,state['actors'],version)
        own=next((x for x in rows if x['actor']==actor),None)
        place=org.get('location_id');known_place=place in w.get('places',{}) and not w['places'][place].get('portable_unlocated')
        # Current scope maps only recognized source sects. Generic
        # organization summaries lacking named current founder/roster are
        # preserved as archives and not fabricated as actual groups.
        reason=''
        if org['kind']!='sect':reason='当前未有可验证的宗门型组织映射；保留来源档案。'
        elif not civilization.identifier(gid):reason='来源组织标识无效。'
        elif not own or not _valid_founder(own['source_role'],org['name']):reason='原档未明确确认玩家是本宗当前宗主、掌门或领袖。'
        elif any(x['actor']!=actor and _valid_founder(x['source_role'],org['name']) for x in rows):reason='来源存在多个领导者声明，须核对当前宗主。'
        elif not known_place:reason='来源组织所在地尚未确认，不能伪造地理位置。'
        elif gid in state.get('organization_migrations',{}):reason='这个来源组织已经迁移，不能再次登记或复发历史收益。'
        elif gid in c.get('groups',{}):reason='已有同标识运行组织，不能覆盖。'
        out.append({'id':gid,'name':org['name'],'kind':org['kind'],'source_path':org['source_path'],
            'location':place,'location_label':w.get('places',{}).get(place,{}).get('label'),
            'members':rows,**({'historical_members':historical} if historical else {}),'declared_counts':deepcopy(org.get('declared_counts',{})),
            'declared_member_count':org.get('declared_member_count'),'available':not reason,
            'reason':reason,'source_digest':ext['source_digest'],'portable_sha256':ext['portable_sha256']})
    return out
def inspect_sources(kernel,actor):
    s=kernel.verify();rows=kernel.records()
    return {'schema':VERSION,'revision':len(rows),'organizations':_inspect(s,rows[0],actor),
            'migrations':deepcopy(list(s.get('organization_migrations',{}).values()))}
def candidate(state,root,actor,org_id,selected,revision,version=VERSION):
    need(type(revision)is int and revision>=1,'invalid base revision')
    need(version in (LEGACY_VERSION,VERSION),'unsupported migration version')
    rows=_inspect(state,root,actor,version);o=next((x for x in rows if x['id']==org_id),None)
    need(o is not None and o['available'],o['reason'] if o else 'unknown source organization')
    need(isinstance(selected,list) and 1<=len(selected)<=200 and all(isinstance(a,str) for a in selected) and len(set(selected))==len(selected) and actor in selected,'must explicitly select unique named members including own founder')
    allowed={x['actor']:x for x in o['members']}
    need(set(selected)<=set(allowed),'selected actor is not a verified named source member')
    # Preserve immutable historical role labels separately. Operational
    # M9 authority has only founder/member; no imported direct-disciple,
    # loyalty, teleportation, earnings or new reward is inferred.
    selected_members=[{**deepcopy(allowed[a]),'operational_role':'founder' if a==actor else 'member'} for a in sorted(selected)]
    result={'schema':version,'base_revision':revision,'owner':actor,'org_id':org_id,'name':o['name'],'kind':'religious',
        'place':o['location'],'place_label':o['location_label'],'source_path':o['source_path'],
        'source_digest':o['source_digest'],'portable_sha256':o['portable_sha256'],
        'selected_members':selected_members,'excluded_members':[deepcopy(x) for x in o['members'] if x['actor'] not in selected],**({'historical_members':deepcopy(o['historical_members'])} if o.get('historical_members') else {}),
        'declared_counts':o['declared_counts'],'declared_member_count':o['declared_member_count'],
        'operational_member_count':len(selected_members),'operational_status':'active' if len(selected_members)>=2 else 'proposed',
        'treasury_status':'unknown_archive_no_native_assets_transferred','governance':'treasury_lock',
        'previous_civilization_sha256':digest(state['civilization'])}
    return {**result,'candidate_sha256':digest(result)}
def preview(kernel,actor,org_id,selected,expected_revision):
    s=kernel.verify();rows=kernel.records();need(expected_revision==len(rows),'stale migration revision')
    c=candidate(s,rows[0],actor,org_id,selected,expected_revision)
    return {'requires_confirmation':True,'candidate':c,'warning':'请核对每个具名角色确属原有组织；只有明确选择的成员进入运行组织。原人数统计不是新NPC名册。迁移不算新入宗/收徒，不发奖励、不转移未确认金库。'}
def _prepare(state,root,command,seq,version=VERSION):
    need(isinstance(command,dict) and set(command)=={'actor','request_id','org_id','selected','candidate_sha256','source_digest','base_revision'} and command['base_revision']==seq-1,'invalid migration command')
    from domain_ledger import key
    need(key(command['request_id']),'invalid migration request ID')
    c=candidate(state,root,command['actor'],command['org_id'],command['selected'],seq-1,version)
    need(c['candidate_sha256']==command['candidate_sha256'] and c['source_digest']==command['source_digest'],'source or candidate confirmation mismatch')
    c1=deepcopy(state['civilization']);t=state['time'];members={m['actor']:m['operational_role'] for m in c['selected_members']}
    c1['groups'][c['org_id']]={'type':c['kind'],'label':c['name'],'place':c['place'],'founder':c['owner'],'members':members,'vault':{},'votes':[],'formed':t,
        'status':c['operational_status'],'goal':'原档已存在组织 · 已确认运行映射','rule':'treasury_lock','rule_proposal':None,
        'archive_roles':{m['actor']:m['source_role'] for m in c['selected_members']},'archive_role_status':'source_labels_not_direct_disciple_binding','archive_existing':True,'registered_runtime_time':t}
    # This is not a historical formation, new join or resource event.
    # Existing M9 counts/rewards, people, beliefs, resources stay unchanged.
    c1['organization_history'].append({'time':t,'group':c['org_id'],'event':'portable_migration','actor':c['owner']})
    c1['organization_history']=c1['organization_history'][-160:]
    need(civilization.conservation(c1)['ok'],'organization migration resource ledger mismatch')
    receipt={**c,'revision':seq,'time':t,'request_id':command['request_id'],'status':'historical_organization_registered','new_join_count':0,'reward_issued':False,'command':deepcopy(command)}
    event={'kind':EVENT,'version':version,'time':t,'command':deepcopy(command),'receipt':receipt,'civilization':c1}
    return event
def apply_event(state,root,event,seq):
    expected=_prepare(state,root,event.get('command'),seq,event.get('version'))
    need(event==expected,'organization migration source or result replay mismatch')
    records=state.setdefault('organization_migrations',{})
    need(not any(r['request_id']==expected['receipt']['request_id'] for r in records.values()),'duplicate migration request ID')
    records[expected['receipt']['org_id']]=deepcopy(expected['receipt']);state['civilization']=deepcopy(expected['civilization'])
def replay_command(kernel,cmd,expected_revision,version=VERSION):
    with kernel.db:
        kernel.db.execute('BEGIN IMMEDIATE');s=kernel.verify();rows=kernel.records()
        need(cmd.get('actor')=='a','wrong imported owner')
        rid=cmd.get('request_id')
        prior=next((r for r in s.get('organization_migrations',{}).values() if r['request_id']==rid),None)
        if prior:
            need(prior['command']==cmd,'request ID reused');return deepcopy(prior)
        need(not any((r.get('command') or {}).get('request_id')==rid for r in rows),'request ID already used')
        need(expected_revision==len(rows),'stale organization migration revision')
        event=_prepare(s,rows[0],cmd,len(rows)+1,version)
        kernel.append(event);kernel.verify()
        return deepcopy(event['receipt'])
def execute(kernel,actor,request_id,expected_revision,org_id,selected,candidate_sha256,source_digest,*,confirmed=False):
    need(confirmed is True,'explicit source membership confirmation required')
    cmd={'actor':actor,'request_id':request_id,'org_id':org_id,'selected':deepcopy(selected),'candidate_sha256':candidate_sha256,'source_digest':source_digest,'base_revision':expected_revision}
    return replay_command(kernel,cmd,expected_revision)
