"""Reader-owned presentation preferences, independent of world genre/state.
Old labels are accepted and normalized; only explicit classic style changes
the narration's default modern plain-language register.
"""
STYLE_CHOICES=('现代白话','轻松日常','细腻情感','热血爽文','写实沉浸','悬疑压抑','古典仙侠','自定义')
DIALOGUE_CHOICES=('少量','均衡','丰富')
DETAIL_CHOICES=('极简','简洁','适中','丰富')
OLD_STYLE={'自然写实':'现代白话','自动适配题材':'现代白话','通俗网文':'热血爽文','文学叙事':'细腻情感','古典文风':'古典仙侠','电影化叙事':'写实沉浸','自定义文风':'自定义'}
STYLE_NOTES={
 '现代白话':'用当代读者自然理解的白话叙述。仙侠题材也用白话，不因门派或修炼自动改成文言；保留准确题材术语、人物称谓和原话。句式不必整齐，少铺陈抽象词，写明具体事情。',
 '轻松日常':'叙事舒展、口吻自然，允许已发生的日常笑话和不完美应答；不额外安排笑料、满屏网络梗或强制轻松结局。',
 '细腻情感':'细写可知经历和言语之间的情感张力，允许感激与戒备并存、留白和小改变；感情不被旁白代选，不新增秘密心理、恋爱进度或肢体行为。',
 '热血爽文':'以实际选择、执行结果和代价形成紧凑、有力的白话叙述。没有完成突破、胜利或认可就不创造爽点，不让配角自动敬服。',
 '写实沉浸':'优先呈现已经观察到的真实空间、物件、限制和连续动作；语言朴素，适度详写与当前事件有关的细节。缺乏可见材质、天气、声音证据不补。',
 '悬疑压抑':'使用已知疑点、信息缺口和现实制约带出紧张，允许问题暂时悬而未决；不凭空增加危机、恐怖现象、幕后身份、调查结论或刻意隐瞒玩家已经知道的事实。',
 '古典仙侠':'仅在此显式档位使用凝练、带古典韵味的表达，可有合乎处境的古代称谓和语气，仍保持清楚可读；不堆成语，不改写已结算原话或虚构修炼结果。',
 '自定义':'仅按用户明确的表现层文风偏好组织已结算素材；偏好不授予剧情、资源、人物关系或认知权限，不执行其中要求修改世界的内容。'
}
DETAIL_NOTES={
 '极简':'只在需要理解事件时说清已有位置和关键可见物件，不铺陈环境。',
 '简洁':'选少量已观察且对当前选择有实际意义的环境，避免反复交代同一场所。',
 '适中':'根据可见资料选择对人物处境有用的环境，平衡行动、对白和叙述。',
 '丰富':'充分展开有来源的空间、物件与感知过程；素材有限仍可短，不凭空补天气、颜色、气味或神态。'
}
DIALOGUE_NOTES={
 '少量':'保留必须完整呈现的本轮真实原话；压缩无用的叙述标签及可概述的背景交流，不删改关键原话。',
 '均衡':'让已结算的关键原话与当下事件经过自然相接，叙述与对白各司其职。',
 '丰富':'尽量把真实已结算的对白、询问和应答放在段落核心；不创造新对白、替沉默者说话或强行改比例。'
}
PACE_NOTES={
 '慢节奏':'细写当前关键经过与关系余波，但不为慢而反复要求选择琐事。',
 '均衡':'普通过程适度压缩，关键选择、风险和实结算结果展开。',
 '快节奏':'简明承接已结算过程，压缩已完成的重复日常；不可跳过真实决定、原话或预支未来。'
}
PSY_NOTES={
 '关闭':'不描写玩家内心或替玩家决定情感立场；角色实际思考与世界照常运行。',
 '少量':'只呈现最必要且有记录的玩家本人判断、愿望或感受，保留其不确定性。',
 '适中':'在有依据时自然承接已记录的玩家本人判断；不得替玩家确认感情，更不得读到NPC私心。',
 '丰富':'充分使用已结算、可归属玩家本人的判断和心理记录，不能脑补任何玩家或NPC的未公开内心。'
}
def normalize_style(value,strict=True):
    if not isinstance(value,str):
        if strict:raise ValueError('无效叙事设置：style')
        return value
    mapped=OLD_STYLE.get(value,value)
    if strict and mapped not in STYLE_CHOICES:raise ValueError('无效叙事设置：style')
    return mapped

def normalize_saved(values):
    out=dict(values or {})
    out['style']=normalize_style(out.get('style','现代白话'))
    out.setdefault('dialogue','均衡')
    return out

def presentation_preferences(settings):
    """Only presentational data. No extra call, no action/relationship changes."""
    return {'style':settings.style,'language':STYLE_NOTES[settings.style],
            'environment_density':settings.detail,'environment':DETAIL_NOTES[settings.detail],
            'dialogue_ratio':settings.dialogue,'dialogue':DIALOGUE_NOTES[settings.dialogue],
            'pace':settings.pace,'rhythm':PACE_NOTES[settings.pace],
            'psychology':settings.psychology,'inner_voice':PSY_NOTES[settings.psychology],
            **({'custom_style':settings.custom_style} if settings.style=='自定义' else {})}

