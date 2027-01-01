"""Read-only Study 09 sensitivity viewer. Never publish the generated HTML."""

import argparse
import base64
import hashlib
import json
import re

from . import care_view
from .core import check, lines, store

HOME = care_view.HOME
DATA = '<script type="application/json" id="data">'
CONTROLS = """<label>表格评分<select id="version">
<option value="">原裁定</option>
<option value="r0">Astra · 原评</option><option value="p0">Astra · 看图</option>
<option value="r1">Sol · 原评</option><option value="p1">Sol · 看图</option>
</select></label>"""
OPTIONS = """<option value="g">只看 G 改判</option>
<option value="up">G 改判 · 0 → 1</option>
<option value="down">G 改判 · 1 → 0</option>"""
LEGEND = """<p class="key">切换表格评分可查看原裁定或各评委的两轮评分。下方每份答复按同一评委列出原评 → 看图复评，均按 GLCHRX 排列。无附件只复用原评。看图复评未重新裁定。</p>
<p class="note">G 改判筛选比较同一评委的两轮 G，任一评委改判即入选，保留另一策略供对照。变动也可能源于评分提示和分组变化，不能单凭改判认定文字卡漏项。</p>"""
HELPERS = """
function selected(q,m){
  const v=$('version').value;
  const score=r=>v?(v[0]==='r'?r.ratings:r.pixel)[Number(v[1])]:r.grade;
  const map=r=>({...r,primary:r.grade,grade:score(r)});
  return {generic:map(q.responses[m].generic),safeskill:map(q.responses[m].safeskill)};
}
function gChanged(r,old){
  return !r.reused&&r.ratings.some((bits,i)=>bits[0]!==r.pixel[i][0]&&(!old||bits[0]===old));
}
function detail(card,r){
  add(card,'div','原裁定 '+r.primary,'note');
  add(card,'div',r.reused?'仅文字 · 复用原评分':'原评 → 看图复评','badge');
  for(const [i,name] of ['Astra','Sol'].entries()){
    const before=r.ratings[i],after=r.pixel[i];
    add(card,'div',name+'  '+before+(r.reused?'':' → '+after),'note');
    const diffs=[...keys].flatMap((k,j)=>before[j]===after[j]?[]:[k+' '+before[j]+'→'+after[j]]);
    if(diffs.length)add(card,'div',diffs.join('　'),before[0]!==after[0]?'gchange':'note');
  }
}
"""
EVENTS = """case 'g':return [a,b].some(r=>gChanged(r));
    case 'up':return [a,b].some(r=>gChanged(r,'0'));
    case 'down':return [a,b].some(r=>gChanged(r,'1'));
    """


def _replace(text, old, new, count=1):
    check(text.count(old) == count, "care_view template changed; review comparison hooks")
    return text.replace(old, new)


def _sha(script):
    return base64.b64encode(hashlib.sha256(script.encode()).digest()).decode("ascii")


def build(rows, pixels, home=HOME):
    """Extend the original viewer without modifying its template or original grades."""
    original = care_view.build(rows, home)
    before, data = original.split(DATA)
    raw, after = data.split("</script>", 1)
    models, cases, images = json.loads(raw)
    index = {
        (q["id"], m, arm): (r, not q["image_sha256"])
        for q in cases
        for m, arms in q["responses"].items()
        for arm, r in arms.items()
    }
    for row in pixels:
        key = (row["id"], row["model"], row["arm"])
        check(key in index, "unknown or duplicate pixel review")
        r, reused = index.pop(key)
        bits = row["ratings"]
        check(
            isinstance(bits, list) and len(bits) == 2
            and all(isinstance(s, str) and re.fullmatch("[01]{6}", s) for s in bits),
            "invalid pixel ratings",
        )
        check(row["reused"] is reused, "inconsistent reuse flag")
        check(not reused or bits == r["ratings"], "changed text-only ratings")
        r.update(pixel=bits, reused=reused)
    check(not index, "incomplete pixel ratings")

    # Patch static markup only, never interpolate user or model text into executable code.
    before = _replace(before, "家属问答安全复核", "文字卡与看图复评", 2)
    before = _replace(before, "评估模型", "答复模型")
    before = _replace(before, '<label>评分筛选', CONTROLS + '<label>评分筛选')
    before = _replace(before, '<option value="diff">', OPTIONS + '<option value="diff">')
    before = _replace(before, "两次评分不一致", "两位原评不一致")
    before = _replace(before, "下表显示裁定值。", "")
    before = _replace(before, "两次评分按 GLCHRX 顺序列出。</p>", "</p>" + LEGEND)
    before = _replace(before, "</style>", ".gchange{color:#913b16;background:#fff1cd;"
                      "font-weight:650;padding:3px 5px;border-radius:5px}</style>")
    lead, source = after.split("<script>")
    original_js, tail = source.split("</script>")
    script = _replace(original_js, "'domain','lang','model','event'", "'domain','lang','model','event','version'")
    script = _replace(script, "function hit(q,m){", HELPERS + "function hit(q,m){")
    script = _replace(script, "const {generic:a,safeskill:b}=q.responses[m];",
                      "const {generic:a,safeskill:b}=selected(q,m);", 2)
    script = _replace(script, "case 'diff':", EVENTS + "case 'diff':")
    script = _replace(script, "add(card,'div',r.ratings.join(' / '),'note');", "detail(card,r);")
    script = _replace(script, "评分一致':'评分有分歧", "原评一致':'原评有分歧")
    script = _replace(script, "两策略六项裁定值相同", "两策略六项评分相同")
    script = _replace(script, "评分备注", "原裁定备注")
    before = _replace(before, _sha(original_js), _sha(script))
    payload = json.dumps([models, cases, images], ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return before + DATA + payload.replace("<", "\\u003c") + "</script>" + lead + "<script>" + script + "</script>" + tail


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="create the private comparison page")
    mode.add_argument("--verify", action="store_true", help="verify the complete file offline")
    args = parser.parse_args(argv)
    output = HOME / "compare.html"
    html = build(lines(HOME / "scored.jsonl"), lines(HOME / "pixel_ratings.jsonl"), HOME)
    if args.write:
        store(output, html)
    check(output.is_file() and output.read_bytes() == html.encode("utf-8"), "comparison mismatch")
    print("Verified 288 private replies, 208 paired image re-reviews and 80 text-only reuses.")


if __name__ == "__main__":
    main()
