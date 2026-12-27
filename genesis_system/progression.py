"""Original new-world practice curriculum; never mutates imported worlds."""
from engine.practice import VERSION
from copy import deepcopy

def configure(manifest):
    if manifest.get('scenario_origin')!='system_assumption':return
    sc=manifest['scenario'];cfg=manifest['textworld'];c=sc['civilization'];ws=sc['world_state']
    # Register only existing, actual knowledge -> skill-dependent production
    # or experiment chains. No fictional combat level or magical effect.
    topics={t for levels in c.get('knowledge',{}).values() for t in levels}
    courses={}
    for topic in sorted(topics):
        recipes=[v for v in c.get('recipes',{}).values() if topic in v.get('requires',[])]
        experiments=[v for v in c.get('experiments',{}).values() if topic in v.get('requires',[])]
        costs=[r.get('input',{}) for r in recipes+experiments if r.get('input') and 'tw_merit' not in r['input']]
        if not costs:continue
        resource=next(iter(sorted(costs[0])))
        places=sorted({j['place'] for j in c.get('jobs',{}).values() if j.get('topic')==topic})
        if not places:continue
        # Plain cultivation has an existing herb-caring job and material bank.
        # The initial confirmed draft teaches novices just the introductory
        # concepts, not enough to earn skilled work or craft immediately.
        is_ordinary=cfg['family']=='东方仙侠' and cfg['subgenre']=='凡人修仙' and topic=='herbal_knowledge'
        if is_ordinary:
            for a,profile in sc['actors'].items():
                if profile.get('occupation')=='宗门杂役':
                    c.setdefault('knowledge',{}).setdefault(a,{}).setdefault(topic,180)
        courses[topic]={'label':{'herbal_knowledge':'药草辨识与处置','repair_knowledge':'修理知识','service_knowledge':'基础加工技艺'}.get(topic,topic),
                        'places':places,'input':{resource:1},'minimum':150,'minutes':60,
                        'gain':110,'stages':[400,650,850,1000]}
    if courses:
        c['progression']={'version':VERSION,'courses':courses}
        manifest['assumptions'].append('修习规则：已知技术在指定地点消耗登记材料并实际经过60分钟；成果改变知识理解度，初阶门槛不等于修为、战斗力或法术。')
