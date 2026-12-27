"""Mobile presentation labels from the bound player's actual visible scope."""
from performance import revision, record

def actor_labels(w, packet=None, raw=None):
    if raw is None:raw=record(w.kernel,1)
    from ane_engine.actor_views import spawn_enabled, visible_actor_labels
    if not spawn_enabled(raw):
        # The genesis actor roster predates dynamic spawning. Consumers select
        # only the actors permitted by the actual current visible packet.
        return {a:v.get('name',a) for a,v in raw['actors'].items()}
    if packet is None:packet=w.view('a')
    through=revision(w.kernel);state=w.kernel.state()
    if set(state.get('actors',{}))==set(raw.get('actors',{})):
        return {a:v.get('name',a) for a,v in raw['actors'].items()}
    return visible_actor_labels(w.kernel,'a',through=through,state=state,packet=packet)

def actor_label(labels,actor):
    return labels.get(actor,'未识之人')
