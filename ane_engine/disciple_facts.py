"""Revision-bound, participant-only V5 discipleship and settlement projection.

No binding, reward, or cultivation gain is inferred from a conversation,
ordinary group join, invitation, rule setting, or proposed exercise.
Training of another actor remains private. Only the owner's actual credited
feedback delta may be shown to that owner; not the other actor's training
progress, hidden profile, raw offer/evidence ID, reserve or asset balance.
"""
from copy import deepcopy
from .actor_views import visible_actor_labels,UNKNOWN_CONTACT

VERSION='TW-domain-5'
KINDS={'domain_disciple','domain_disciple_response','domain_training'}
COMMAND_SCHEMA='TW-disciple-command-1'
RESPONSE_SCHEMA='TW-disciple-response-1'
COMMAND_STATUSES={'pending','cancelled'}
RESPONSE_STATUSES={'accepted','rejected','ended'}
_TRAINING={'started':'training_started','completed':'training_completed','interrupted':'training_interrupted'}

def _is_v5(row):
    return row.get('version')==VERSION

def _group(gid):
    from presentation_units import organization_label
    label=organization_label(gid)
    return label[:80] if isinstance(label,str) and any('\u3400'<=c<='\u9fff' for c in label) else '本人所属组织'

def _role(r,viewer,seq,schema,statuses):
    if not isinstance(r,dict) or r.get('schema')!=schema or r.get('revision')!=seq or r.get('status') not in statuses or viewer is None:return None
    if viewer==r.get('master') and viewer!=r.get('target'):return 'master'
    if viewer==r.get('target') and viewer!=r.get('master'):return 'disciple'
    return None

def _collector_text(status,side):
    return {
      ('pending','master'):'我已提出收徒邀请，对方尚未决定。',
      ('pending','disciple'):'收到收徒邀请，仍可自主接受或拒绝。',
      ('cancelled','master'):'我已取消尚未回应的收徒邀请。',
      ('cancelled','disciple'):'对方已经取消收徒邀请。',
      ('accepted','master'):'对方已自主接受，师徒关系实际登记；并不表示效忠或好感。',
      ('accepted','disciple'):'我已自主接受师徒关系，仍独立决定行为。',
      ('rejected','master'):'对方已自主拒绝，未登记师徒关系。',
      ('rejected','disciple'):'我已自主拒绝师徒邀请。',
      ('ended','master'):'实际组织关系终止，师徒登记已失效。',
      ('ended','disciple'):'实际组织关系终止，师徒登记已失效。',
    }[(status,side)]

def _visible_label(kernel,viewer,seq,actor):
    known=visible_actor_labels(kernel,viewer,through=seq).get(actor)
    return known if isinstance(known,str) and known not in (actor,UNKNOWN_CONTACT,'') else '对方'

def _disciple(kernel,f,r,viewer,side,seq,ordinals=()):
    q=deepcopy(f);status=r['status'];peer=r['target'] if side=='master' else r['master']
    name=_visible_label(kernel,viewer,seq,peer)
    group=_group(r['group'])
    actual=kernel.state(through=seq)
    g=(actual.get('civilization') or {}).get('groups',{}).get(r['group'],{})
    if viewer in (g.get('members') or {}) and isinstance(g.get('label'),str) and g['label'].strip():group=g['label'][:80]
    text={
      ('pending','master'):'我已向'+name+'提出收徒邀请，对方尚未决定，未登记师徒关系。',
      ('pending','disciple'):'我收到'+name+'的收徒邀请，尚未决定是否接受。',
      ('cancelled','master'):'我已取消向'+name+'提出且尚未回应的收徒邀请，未登记师徒关系。',
      ('cancelled','disciple'):name+'已经取消收徒邀请，未登记师徒关系。',
      ('accepted','master'):name+'已自主接受收徒邀请，直接师徒关系已实际登记；并不表示效忠或好感。',
      ('accepted','disciple'):'我已自主接受'+name+'的师徒邀请，直接师徒关系已实际登记；仍独立决定行为。',
      ('rejected','master'):name+'已自主拒绝收徒邀请，未登记师徒关系。',
      ('rejected','disciple'):'我已自主拒绝'+name+'的收徒邀请，未登记师徒关系。',
      ('ended','master'):'我与'+name+'相关的实际组织关系终止，直接师徒登记已失效。',
      ('ended','disciple'):'我与'+name+'相关的实际组织关系终止，直接师徒登记已失效。',
    }[(status,side)]
    q['sentence']=text
    q['settlement']={'kind':'disciple','status':status,'side':side,'counterparty':name,'group':group}
    q['locator']={'row':seq,'source':'verified_disciple_receipt','ref':q['id']}
    if ordinals:q['locator']['receipt_ordinals']=list(ordinals)
    return q

def _num(x):return type(x)is int and abs(x)<=10**12
def _delta(change):
    if not isinstance(change,dict):return None
    b,a,d=change.get('before'),change.get('after'),change.get('delta')
    return (b,a,d) if all(_num(x) for x in (b,a,d)) and a-b==d else None

def _name(seed,target,key):
    rec=(seed.get(target) or {}).get(key) or {}
    label=rec.get('label')
    if isinstance(label,str) and label.strip() and len(label)<=100:return label
    return {'balances':'本人已结算货币','inventory':'本人已结算物品','attributes':'本人已结算属性'}.get(target,'本人已结算状态')

def _owner_changes(seed,r,targets):
    out=[]
    for change in r.get('changes',[]):
        vals=_delta(change)
        if vals is None or change.get('target') not in targets:continue
        b,a,d=vals;label=_name(seed,change['target'],change.get('key'))
        if d>0:out.append({'label':label,'before':b,'after':a,'delta':d})
    return out

def _base_fact(row,seq,index,viewer,kind,text,info,source):
    rid=f'E{seq}.{index}'
    return {'id':rid,'seq':seq,'index':index,'time':row['time'],'actor':viewer,'kind':kind,'weight':9,'sentence':text,
            'settlement':info,'locator':{'row':seq,'source':source,'ref':rid}}

def _tx(row,seq,seed,viewer,existing):
    # The verified command and receipt must both designate the actual actor.
    r=row.get('receipt') or {};cmd=row.get('command') or {}
    if not _is_v5(row) or row.get('kind')!='domain_tx' or r.get('revision')!=seq or cmd.get('actor')!=viewer or r.get('command')!=cmd:return None
    idx=existing['index'] if existing is not None else 87001
    if isinstance(r.get('disciple_reward'),dict) and seed.get('owner')==viewer:
        changes=_owner_changes(seed,r,{'balances','inventory'})
        if not changes:return None
        text='已另行实际结算收徒奖励：'+'；'.join(f"{x['label']}：{x['before']} → {x['after']}" for x in changes)+'。'
        return _base_fact(row,seq,idx,viewer,'domain_receipt',text,{'kind':'disciple_reward','status':'rewarded','changes':changes},'verified_separate_disciple_reward')
    fb=r.get('feedback')
    if isinstance(fb,dict) and seed.get('owner')==viewer:
        unit=fb.get('unit');credited=fb.get('credited');changes=_owner_changes(seed,r,{'attributes'})
        if not isinstance(unit,str) or not unit.strip() or len(unit)>64 or not _num(credited) or credited<=0 or len(changes)!=1 or changes[0]['delta']!=credited:return None
        x=changes[0]
        text=f"已另行实际结算师徒修习反馈：{x['label']}：{x['before']} → {x['after']}；本人本次取得{credited}{unit}。"
        return _base_fact(row,seq,idx,viewer,'domain_receipt',text,{'kind':'disciple_feedback','status':'credited','unit':unit,'credited':credited,'changes':changes},'verified_separate_disciple_feedback')
    train=r.get('training')
    if isinstance(train,dict) and train.get('actor')==viewer and train.get('phase') in _TRAINING:
        phase=train['phase'];unit=train.get('unit')
        if not isinstance(unit,str) or not unit.strip() or len(unit)>64:return None
        if phase=='started':
            if r.get('changes'):return None
            text='我已实际开始一段修习；本段尚未结算，不产生新成长。'
            info={'kind':'domain_training','status':'training_started','unit':unit}
        else:
            b,a,g=train.get('before'),train.get('after'),train.get('growth')
            if not all(_num(x) for x in (b,a,g)) or a-b!=g or g<0 or (phase=='interrupted' and (g or r.get('changes'))):return None
            text=(f'我的本次修习已实际结算：{b} → {a}；本次增长{g}{unit}。' if phase=='completed' else '我的本次修习已中断，没有新的成长。')
            info={'kind':'domain_training','status':_TRAINING[phase],'unit':unit,'growth':g,'before':b,'after':a}
        return _base_fact(row,seq,idx,viewer,'domain_training',text,info,'verified_private_actor_training')
    return None

def include_discipleship(kernel,rows,facts,viewer,after,through):
    """Add/rewrite only verified V5 receipts inside this actual history window."""
    from domain_ledger import seed_at
    root_seed=seed_at(rows[0]) or {}
    pending_tx={};out=[];used={}
    for f in sorted(facts,key=lambda x:(x['seq'],x['index'])):
        seq=f['seq'];row=rows[seq-1]
        if f['kind']=='domain_disciple':
            r=row.get('receipt') or {};side=_role(r,viewer,seq,COMMAND_SCHEMA,COMMAND_STATUSES)
            if row.get('kind')=='domain_disciple' and _is_v5(row) and side and f['sentence']==_collector_text(r['status'],side):
                out.append(_disciple(kernel,f,r,viewer,side,seq))
        elif f['kind']=='domain_disciple_response':
            # Match ordered exact collector facts to real participant receipts,
            # consuming ordinals so two identical outcomes cannot misattribute
            # one person's acceptance to another invited person.
            if row.get('kind')!='batch':continue
            taken=used.setdefault(seq,set())
            for j,r in enumerate(row.get('domain_disciple_receipts',[]),1):
                side=_role(r,viewer,seq,RESPONSE_SCHEMA,RESPONSE_STATUSES)
                if j not in taken and side and f['sentence']==_collector_text(r['status'],side):
                    out.append(_disciple(kernel,f,r,viewer,side,seq,(j,)));taken.add(j);break
        elif f['kind']=='domain_receipt' and row.get('kind')=='domain_tx' and _is_v5(row) and any(isinstance((row.get('receipt') or {}).get(x),dict) for x in ('disciple_reward','feedback','training')):
            # Remove legacy owner-only generic text, which must not expose
            # another person's training or the private author rule title.
            pending_tx[seq]=f
        else:out.append(f)
    if viewer is not None:
        for seq in range(after+1,through+1):
            row=rows[seq-1]
            if row.get('kind')=='domain_tx' and _is_v5(row):
                f=_tx(row,seq,root_seed,viewer,pending_tx.get(seq))
                if f is not None:out.append(f)
    return sorted(out,key=lambda x:(x['seq'],x['index']))
