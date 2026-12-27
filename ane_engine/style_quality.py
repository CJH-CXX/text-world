"""Low-cost contextual writing warnings, not censorship or model scoring.
They never mutate a world, rewrite actual dialogue, or request another API.
"""
import re
from collections import Counter

ARCHAIC=('吾等','尔等','汝等','此乃','吾乃','尔乃','然也','岂可','吾观','汝可','阁下可知','不若','遂即','方知此事')
STACKED=('难以言喻','不易察觉','极其复杂','无比深邃','若有若无','无法形容','无形的压迫','浓郁而深沉','极为微妙','莫名的复杂')
TEMPLATES=('就在此时','这一刻','缓缓地','仿佛有一股','眼神中','他的目光落在','她的目光落在')

def _grams(t):
    cleaned=re.sub(r'[^\u3400-\u9fff]','',t)
    return {cleaned[i:i+3] for i in range(max(0,len(cleaned)-2))}

def check_style(paragraphs,settings,scene='',source=()):
    texts=[str(p.get('text','')) for p in paragraphs]
    plain=[re.sub(r'「[^」]*」','',p) for p in texts]
    joined=''.join(plain);warnings=[]
    def warn(issue,reason):warnings.append({'issue':issue,'reason':reason})
    # A few historical terms or a character's reported speech never trigger
    # a warning; flag repeated narrator register mismatch only.
    custom_classic=settings.style=='自定义' and any(x in settings.custom_style for x in ('古风','古典','文言'))
    if settings.style!='古典仙侠' and not custom_classic and sum(joined.count(w) for w in ARCHAIC)>=3 and (len(plain)>=2 or len(joined)>120):
        warn('文言堆叠','当前选择并非古典仙侠；题材术语、角色原话可以保留，旁白连续使用古典套句时考虑直白说明。')
    if len(plain)>=2 and sum(joined.count(w) for w in STACKED)>=4:warn('修饰堆砌','多次抽象修饰可能盖住事件及已知细节；不必删去有意义的真实观察。')
    repeated=Counter(w for t in plain for w in TEMPLATES if w in t)
    if len(plain)>=3 and any(n>=3 for n in repeated.values()):warn('模板衔接','相似转场或万能神态跨段重复，建议由实际行动与话题变化承接。')
    # Near duplicates are a suggestion, never a reason to erase a real repeated
    # world action. Only longer non-dialogue text is compared.
    gs=[_grams(t) for t in plain if len(t)>=45]
    if any(len(a&b)>=.76*max(len(a|b),1) for i,a in enumerate(gs) for b in gs[i+1:] if len(a)>=20 and len(b)>=20):
        warn('叙述停滞','较长的旁白段落高度相似；先核实是否确有重复事件，再考虑合并已结算日常。')
    if sum(bool(re.search(r'(?:^|\n)\s*(?:【[^】]+】|(?:属性|资产|等级|奖励|体力|境界|装备|任务|贡献点|现金)\s*[：:])',t)) for t in plain)>=3:
        warn('面板复述','连续多段类似状态表；系统卡片和数值栏已有独立显示，正文宜保留与选择有关的真实数值。')
    # Distinct speakers only. Existing exact quotes are preserved even if the
    # actual NPC model has similar phrasing; this is an upstream style signal.
    voices={}
    for f in source:
        q=f.get('quote');actor=f.get('actor')
        if f.get('phase')=='current' and f.get('kind')=='say' and isinstance(actor,str) and isinstance(q,str):
            q=re.sub(r'[\s，。！？：:；;]','',q)
            if len(q)>=10:voices.setdefault(actor,[]).append(q)
    if len(voices)>=3:
        markers=('我理解','我认为','我能够理解','我会尊重','让我们','我们应该理性','你的感受','我很感谢')
        regular=sum(any(any(m in q for m in markers) for q in qs) for qs in voices.values())
        if regular>=3:warn('人物声线趋同','多位人物在本场使用类似周全解释句，这是角色决策语言的反馈信号；原话照录，不改真实对白。')
    return warnings
