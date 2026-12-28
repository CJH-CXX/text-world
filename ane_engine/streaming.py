"""Incremental, bounded presentation of real provider content.

Only complete JSON paragraph objects or plaintext paragraphs separated by a
blank line enter the same player-visible source checks as the final draft.
These are provisional editorial text, not new world facts. No database writes
or artificial typing, and no callbacks for individual tokens.
"""
import json,re,time
from .presentation import MAX_RAW,normalize_response,screen_paragraphs,PresentationError,plain_completed_chunks

SCHEMA='tw.ane.stream/1'
# Transport sends only assistant content; reject explicit reasoning blocks here
# as a second barrier. Never attempt to decode arbitrary wrapper/debug text.
THINK=re.compile(r'^\s*<(?:think|analysis|reasoning)>',re.I)
FENCE=re.compile(r'^\s*```(json|markdown|md|text)?[ \t]*\r?\n',re.I)
ROOT_ARRAY=re.compile(r'^\s*\{\s*"paragraphs"\s*:\s*\[')
ROOT_LIST=re.compile(r'^\s*\[\s*\{')
BREAK=re.compile(r'\r?\n[ \t]*\r?\n')
REF_LINE=re.compile(r'^\s*\[[EBISRP]\d+(?:\.\d+)*\s*\]')
CLOSED_THINK=re.compile(r'^\s*<(think|analysis|reasoning)>.*?</\1>\s*',re.I|re.S)

def cancelled(cancel):
    if cancel is None:return False
    try:
        f=getattr(cancel,'is_set',None)
        return bool(f() if callable(f) else cancel()) if callable(f) or callable(cancel) else False
    except Exception:return False

def body(raw):
    # A reasoning-tagged prefix is never rendered. If the explicit block ends,
    # allow the ordinary content following it, but no inner reasoning tokens.
    t=raw.lstrip('\ufeff \t\r\n')
    while THINK.match(t):
        m=CLOSED_THINK.match(t)
        if not m:return None
        t=t[m.end():]
    if t.startswith('```'):
        fence=FENCE.match(t)
        if not fence:return None
        t=t[fence.end():]
    return t

def complete_rows(raw):
    """Return only unambiguously completed objects/paragraphs in raw prefix.

    Incomplete JSON and incomplete trailing Markdown are not accepted on
    cancellation/network loss, even if the final sentence ends in punctuation.
    Nonstandard nested envelopes are handled by final normalization only.
    """
    t=body(raw)
    if not t:return [],'pending'
    match=ROOT_ARRAY.match(t) or ROOT_LIST.match(t)
    if match:
        dec=json.JSONDecoder(); rows=[]; i=match.end()
        if t[:i].rstrip().endswith('{'):i-=1
        while len(rows)<40:
            while i<len(t) and t[i] in ' \t\r\n,':i+=1
            if i>=len(t) or t[i]!='{':break
            try:obj,end=dec.raw_decode(t,i)
            except (ValueError,RecursionError):break
            if not isinstance(obj,dict):break
            rows.append(obj);i=end
        return rows,'json_prefix'
    # Ambiguous JSON-like prefix, arbitrary wrappers or explicit reasoning only
    # cannot be a plaintext paragraph even if they contain blank lines.
    if t.startswith(('{','"','```','<')) or (t.startswith('[') and not REF_LINE.match(t)):return [],'pending'
    # Explicit paragraph-terminal citation + newline is also a firm
    # boundary; do not delay the whole scene for a missing Markdown blank.
    complete,_tail=plain_completed_chunks(t)
    if not complete:return [],'pending'
    return complete[:40],'plaintext_prefix'

class NarrativeStream:
    def __init__(self,emit,source,current,target,notes=(),*,player_name=None,psychology=None,portable_context=False,spawn_context=False,spawned_labels=(),settlement_context=False,disciple_context=False,archive_org_labels=()):
        self.emit=emit;self.source=source;self.current=current;self.target=target;self.notes=notes;self.player_name=player_name;self.psychology=psychology;self.portable_context=portable_context;self.spawn_context=spawn_context;self.spawned_labels=tuple(spawned_labels);self.settlement_context=settlement_context;self.disciple_context=disciple_context;self.archive_org_labels=tuple(archive_org_labels)
        self.content='';self.delta_count=0;self.emitted=[];self.delivered_count=0;self.accepted=[];self.rows=[];self.format='pending'
        self.over_limit=False;self.callback_failed=False;self.started=time.monotonic()
    def event(self,typ,**values):
        if not callable(self.emit) or self.callback_failed:return False
        try:
            self.emit({'schema':SCHEMA,'type':typ,**values});return True
        except Exception:
            # UI disconnected or callback failed: do not let UI errors abort
            # provider accounting, world persistence, or final factual output.
            self.callback_failed=True;return False
    def start(self,source_hash,opening):
        self.event('start',source_hash=source_hash,target_chars=list(self.target),opening=bool(opening),provisional=True)
    def feed(self,delta):
        if not isinstance(delta,str) or not delta or self.over_limit:return
        self.delta_count+=1
        if len(self.content)+len(delta)>MAX_RAW:
            self.over_limit=True;return
        previous=self.content[-3:];self.content+=delta
        # No parsing on arbitrary individual tokens; only when a row or
        # paragraph could have completed. Escaped braces may trigger a check,
        # but raw_decode will not mistake strings for complete JSON objects.
        if '}' not in delta and '\n' not in previous+delta:return
        self._preview()
    def _preview(self):
        rows,fmt=complete_rows(self.content)
        if len(rows)<=len(self.rows):return
        self.rows=rows;self.format=fmt
        try:
            normalized,flags=normalize_response(rows)
            accepted,_,_,_=screen_paragraphs(normalized,self.source,self.current,flags,self.target,self.notes,player_name=self.player_name,psychology=self.psychology,portable_context=self.portable_context,spawn_context=self.spawn_context,spawned_labels=self.spawned_labels,settlement_context=self.settlement_context,disciple_context=self.disciple_context,archive_org_labels=self.archive_org_labels)
        except PresentationError:return
        self.accepted=accepted
        # Prefix parsing is append-only. Should a malformed provider change
        # prior screened text, do not issue a confusing live replacement;
        # final authoritative DTO will replace all provisional text.
        old=[(p['text'],p['refs']) for p in accepted[:len(self.emitted)]]
        if old!=self.emitted:return
        for p in accepted[len(self.emitted):]:
            index=len(self.emitted);self.emitted.append((p['text'],p['refs']))
            if self.event('paragraph',index=index,text=p['text'],refs=list(p['refs']),provisional=True,mode='live_content'):self.delivered_count+=1
    def completed(self):
        """Canonical candidates for an interrupted stream, without raw tail."""
        # Cancellation may follow immediately after a callback; the buffer
        # is authoritative. Never treat error-body/exception text as content.
        rows,fmt=complete_rows(self.content)
        candidates,flags=normalize_response(rows)
        flags.update({'truncated':True,'format':fmt})
        return candidates,flags
    def final(self,result):
        count=len(result.get('sections',[{}])[0].get('paragraphs',[])) if result.get('sections') else 0
        self.event('final',status=result.get('literary_status','fallback'),reason=result.get('literary_reason',''),
                   paragraph_count=count,elapsed_ms=round((time.monotonic()-self.started)*1000),
                   cancelled=bool(result.get('stream_cancelled')),replace=True,
                   partial=result.get('literary_status')=='partial',streamed_paragraph_count=self.delivered_count)

