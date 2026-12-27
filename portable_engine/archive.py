"""Verify optional original-visible conversational chapter evidence.

A chapter archive is independent of the simulation ledger. Do not turn old
chapter prose into NPC observations or executed pending choices. Recovered
visible text may omit original rich media. Raw source evidence stays private.
"""
from copy import deepcopy
import re
from .portable import (SCHEMA, PortableError, _decode, _check_tree, _list, _map, _id,
                       _str, _integer, need, sha, digest, validate, MAX_HISTORY)

ARCHIVE_SCHEMA="textworld.private.original_conversation_archive/1"


_WIDGET=re.compile(r"\ue200[^\ue201]*\ue201")
_CHAPTER=re.compile(r"第\s*([零〇一二三四五六七八九十百两\d]+)\s*章")
def _chapter_number(heading):
    if not isinstance(heading,str):return None
    m=_CHAPTER.search(heading)
    if not m:return None
    v=m[1]
    if v.isascii() and v.isdigit():return int(v)
    digits={"零":0,"〇":0,"一":1,"二":2,"两":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9}
    total=0;part=0
    for token in v:
        if token in digits:part=digits[token]
        elif token in ("十","百"):total+=(part or 1)*(10 if token=="十" else 100);part=0
        else:return None
    return total+part


def derive_records(portable,archive):
    """Strictly derive original-visible reading rows from the supplied source
    slices, including a precise missing-numbered-chapter list where supplied.
    A valid hash is integrity, not proof that a source publisher is genuine.
    """
    need(isinstance(archive,dict) and archive.get("schema")==ARCHIVE_SCHEMA,"archive_schema","原文章节证据版本无效。")
    _check_tree(archive)
    source=portable["metadata"]["source"];link=_map(archive.get("snapshot_import_evidence"))
    need(link.get("sha256")==source.get("source_digest"),"archive_source_mismatch","章节证据不属于该来源快照。")
    original=_map(portable["extensions"].get("original"));summaries=_list(original.get("history"))
    need(link.get("reported_history_summary_count")==len(summaries) and link.get("history_summaries_from_snapshot")==summaries,
         "archive_source_mismatch","章节证据的原始摘要与该来源快照不同。")
    source_rows=archive.get("source_messages")
    need(isinstance(source_rows,list) and 0<len(source_rows)<=4096,"archive_sources","原始消息证据列表无效。")
    source_by_id={};source_order={}
    for index,m in enumerate(source_rows):
        need(isinstance(m,dict) and isinstance(m.get("message_id"),str) and m["message_id"] not in source_by_id
             and m.get("role") in ("user","assistant") and isinstance(m.get("text"),str)
             and type(m.get("start_offset"))is int and type(m.get("end_offset"))is int
             and 0<=m["start_offset"]<=m["end_offset"] and m["end_offset"]-m["start_offset"]==len(m["text"])
             and sha(m["text"])==m.get("sha256"),"archive_source_hash","原始消息文本、偏移或哈希校验失败。")
        source_by_id[m["message_id"]]=m
        source_order[m["message_id"]]=index
    coverage=_map(archive.get("coverage"))
    expected=coverage.get("chapters_expected");reported=coverage.get("chapters_recovered_visible_text")
    missing=coverage.get("missing_numbered_chapters");chapter_rows=archive.get("chapters")
    need(type(expected)is int and 1<=expected<=MAX_HISTORY and
         type(reported)is int and 0<=reported<=expected and isinstance(chapter_rows,list) and len(chapter_rows)==reported,
         "archive_coverage","原文章节范围与实际记录数不一致。")
    actual_chapter=portable["timeline"].get("chapter")
    need(actual_chapter is None or expected<=actual_chapter,"archive_coverage","历史证据超出当前存档已报告章节。")
    need(isinstance(missing,list) and all(type(x)is int and 1<=x<=expected for x in missing) and len(set(missing))==len(missing),
         "archive_coverage","原文章节缺失列表无效。")
    records=[];numbers=set();used_slices={};last_slice=None;last_chapter=0
    excluded=[]
    for reconstruction in _list(archive.get("later_reconstruction_not_original")):
        if isinstance(reconstruction,dict) and isinstance(reconstruction.get("message_id"),str):
            excluded.append((reconstruction["message_id"],reconstruction.get("start_offset"),reconstruction.get("end_offset")))
    for i,c in enumerate(chapter_rows):
        need(isinstance(c,dict) and type(c.get("number"))is int and 1<=c["number"]<=expected and c["number"] not in numbers
             and c.get("status")=="recovered_original_visible_text" and _str(c.get("title"),256) is not None,
             "archive_chapter","原文章节编号、状态或标题不一致。")
        need(c["number"]>last_chapter,"archive_chapter","章节源顺序颠倒。");last_chapter=c["number"]
        numbers.add(c["number"]);parts=c.get("source_parts")
        need(isinstance(parts,list) and 1<=len(parts)<=512,"archive_parts","缺少实际来源文本切片。")
        texts=[];readers=[];part_omission=False;numbered=0
        for part_index,part in enumerate(parts):
            need(isinstance(part,dict) and isinstance(part.get("message_id"),str)
                 and part["message_id"] in source_by_id,"archive_parts","章节切片缺原始消息。")
            m=source_by_id[part["message_id"]]
            start=part.get("start_offset");end=part.get("end_offset")
            need(m["role"]=="assistant" and type(start)is int and type(end)is int and
                 m["start_offset"]<=start<end<=m["end_offset"],
                 "archive_parts","章节切片角色、偏移或范围无效。")
            position=(source_order[part["message_id"]],start)
            need(last_slice is None or position>=last_slice,"archive_parts","章内或章节间的原始消息顺序不一致。")
            last_slice=position
            for left,right in used_slices.get(part["message_id"],[]):
                need(end<=left or start>=right,"archive_parts","原始消息切片重叠，不能重复计作正文章节。")
            used_slices.setdefault(part["message_id"],[]).append((start,end))
            for mid,left,right in excluded:
                if mid==part["message_id"]:
                    need(type(left)is int and type(right)is int and (end<=left or start>=right),"archive_parts","后期复写文本不可计作原文章节。")
            kind=part.get("kind")
            need(kind in ("numbered_original","same_number_continuation","unnumbered_settled_exchange_interlude"),
                 "archive_parts","切片类型不能作为可见原文章节。")
            if kind=="numbered_original":
                numbered+=1
                heading=part.get("heading")
                need(part_index==0 and _chapter_number(heading)==c["number"] and heading in part.get("text",""),
                     "archive_parts","编号原文标题与该章节不一致。")
            else:need(part_index>0,"archive_parts","续段必须紧随该章的真实起点。")
            txt=part.get("text");reader=part.get("reader_text")
            need(isinstance(txt,str) and isinstance(reader,str) and part.get("source_message_sha256")==m["sha256"]
                 and m["text"][start-m["start_offset"]:end-m["start_offset"]]==txt and sha(txt)==part.get("sha256"),
                 "archive_part_hash","章节切片与原始消息不一致。")
            cleaned,count=_WIDGET.subn("",txt)
            need(reader==cleaned and type(part.get("omitted_inline_widgets"))is int and part["omitted_inline_widgets"]==count,
                 "archive_part_hash","阅读版只允许移除明确定界的内联富媒体标记，不可删改原正文。")
            need(type(part.get("content_omitted"))is bool,"archive_parts","原始文本省略状态必须明确。")
            part_omission=part_omission or part["content_omitted"]
            texts.append(txt);readers.append(reader)
        need(numbered==1,"archive_parts","每一编号章节必须有唯一经验证的原始起点。")
        visible="\n\n".join(texts);reader="\n\n".join(readers)
        need(c.get("text")==visible and c.get("reader_text")==reader
             and sha(visible)==c.get("text_sha256") and sha(reader)==c.get("reader_text_sha256")
             and type(c.get("source_text_codepoints"))is int and c["source_text_codepoints"]==sum(len(t) for t in texts)
             and type(c.get("content_omitted"))is bool and c["content_omitted"]==part_omission,
             "archive_chapter_hash","章节原文、阅读版、来源长度或省略标记不一致。")
        records.append({"id":_id("originalchapter",c["number"]),"chapter":c["number"],"title":c["title"],
                        "date":None,"kind":"original","text":reader,
                        "text_sha256":c["reader_text_sha256"],"original_text_sha256":c["text_sha256"],
                        "source_path":"/extensions/original_conversation_archive/chapters/"+str(i),
                        "content_omitted":c["content_omitted"],"known_to":[],
                        "source_scope":"recovered_original_visible_text"})
    need(set(range(1,expected+1))-numbers==set(missing),"archive_coverage","恢复章节和缺失清单不相符。")
    for n in sorted(missing):
        records.append({"id":_id("missingchapter",n),"chapter":n,"title":None,"date":None,"kind":"missing",
                        "text":None,"source_path":"/extensions/original_conversation_archive/coverage/missing_numbered_chapters",
                        "known_to":[],"source_scope":"explicit_source_gap"})
    records.sort(key=lambda x:x["chapter"])
    return records


def merge_archive(portable,archive):
    """Return a new normalized object; never change the original summaries
    and never change current chapter, pending events, actors or resources.
    Existing same archive is idempotent; a different archive requires review.
    """
    report=validate(portable);need(report["ok"],"invalid_portable","先验证基础世界档案。")
    value,text,raw_digest,size=_decode(archive,"json")
    p=deepcopy(portable);ext=p["extensions"]
    existing=ext.get("original_conversation_archive")
    if existing is not None:
        need(digest(existing)==digest(value),"archive_conflict","已附加不同的章节证据；请重新建立待确认档案。")
        verify_embedded(p);return p
    records=derive_records(p,value)
    original=list(p["historical_archive"]["entries"])
    need(len(original)+len(records)<=MAX_HISTORY,"history_limit","历史档案总条数超过安全上限。")
    need(not any(x["id"] in {r["id"] for r in records} for x in original),"archive_conflict","原文章节标识重复。")
    p["historical_archive"]["entries"]=records+original
    p["historical_archive"]["kind"]="mixed" if original else "original"
    # Exact numbered visible-text coverage, not the recovery of rich media.
    p["historical_archive"]["coverage"]="complete"
    ext["original_conversation_archive"]=deepcopy(value)
    ext["original_conversation_archive_text"]=text
    ext["original_conversation_archive_receipt"]={"schema":ARCHIVE_SCHEMA,"source_digest":raw_digest,
        "canonical_sha256":digest(value),"byte_length":size,
        "reported_numbered_chapters":value["coverage"]["chapters_expected"],
        "recovered_visible_chapters":value["coverage"]["chapters_recovered_visible_text"],
        "missing_numbered_chapters":deepcopy(value["coverage"]["missing_numbered_chapters"]),
        "complete_original_rich_media":bool(value["coverage"].get("complete_original_rich_media")),
        "summary_count_preserved":sum(x["kind"]=="summary_only" for x in original)}
    ext.setdefault("unresolved",[]).append({"path":"/extensions/original_conversation_archive","code":"visible_text_scope",
         "message":"编号章节原始可见文本按来源切片恢复；富媒体和被省略内容不虚构。原有摘要仍独立保存，后期重写不当原文。",
         "severity":"warning"})
    verify_embedded(p)
    need(validate(p)["ok"],"invalid_portable","合并原文章节后档案无法验证。")
    return p


def verify_embedded(p):
    ext=p["extensions"]
    if "original_conversation_archive" not in ext:
        need("original_conversation_archive_receipt" not in ext and "original_conversation_archive_text" not in ext,
             "archive_source_mismatch","章节证据收据缺少实际来源。")
        return True
    arc=ext["original_conversation_archive"];receipt=ext.get("original_conversation_archive_receipt")
    text=ext.get("original_conversation_archive_text")
    need(isinstance(receipt,dict) and isinstance(text,str),"archive_source_hash","原文章节证据收据缺失。")
    value,raw,hash_value,size=_decode(text,"json")
    need(value==arc and receipt.get("schema")==ARCHIVE_SCHEMA and receipt.get("source_digest")==hash_value
         and receipt.get("canonical_sha256")==digest(arc) and receipt.get("byte_length")==size,
         "archive_source_hash","附加的原始章节数据或来源哈希不一致。")
    expected=derive_records(p,arc)
    actual=[x for x in p["historical_archive"]["entries"] if isinstance(x,dict) and
            isinstance(x.get("source_path"),str) and x["source_path"].startswith("/extensions/original_conversation_archive/")]
    need(actual==expected,"archive_chapter_hash","保存的阅读章节与实际源切片不一致。")
    remaining=[x for x in p["historical_archive"]["entries"] if x not in actual]
    # Original legacy summaries MUST remain verbatim, distinct from the
    # recovered originals. Don't treat summary count as missing chapters.
    raw_summaries=_list(_map(ext.get("original")).get("history"))
    kept=[x for x in remaining if x.get("kind")=="summary_only" and str(x.get("source_path","")).startswith("/history/")]
    need(len(kept)==len(raw_summaries),"archive_source_mismatch","原外部历史摘要被改写或遗失。")
    for i,row in enumerate(raw_summaries):
        source=row.get("event") or row.get("summary") or row.get("text") if isinstance(row,dict) else row
        need(any(x.get("source_path")=="/history/"+str(i) and x.get("text")==source for x in kept),
             "archive_source_mismatch","原外部历史摘要与来源不一致。")
    expected_receipt={"schema":ARCHIVE_SCHEMA,"source_digest":hash_value,"canonical_sha256":digest(arc),"byte_length":size,
        "reported_numbered_chapters":arc["coverage"]["chapters_expected"],
        "recovered_visible_chapters":arc["coverage"]["chapters_recovered_visible_text"],
        "missing_numbered_chapters":arc["coverage"]["missing_numbered_chapters"],
        "complete_original_rich_media":bool(arc["coverage"].get("complete_original_rich_media")),
        "summary_count_preserved":len(kept)}
    need(receipt==expected_receipt,"archive_source_mismatch","章节证据覆盖收据不一致。")
    return True
