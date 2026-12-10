# -*- coding: utf-8 -*-
"""
checker.py · 线性一致性检查器
==============================
对应课件第八章：对并发读写历史给出"可线性化 / 不可线性化"判定。

线性一致（Linearizability）的判定两句话：
  存在一个把所有操作排成一列的串行顺序，使得
  ① 每个读都返回"它前面最近一次写"的值；
  ② 这个顺序尊重实时顺序：A 的返回时刻 < B 的调用时刻 ⇒ A 必须排在 B 前面。

实现：回溯搜索 + 剪枝。朴素回溯是阶乘级 n!，做两件优化：
  剪枝一（按 key 分组）：单键操作之间只有同键才互相约束 → 拆开分别判；
  剪枝二（实时顺序）：每一步只允许"没有更早返回的未执行操作挡在前面"的候选。
  步数超上限 → 返回"未判定"（ok=None），不硬判违规（宁可判不了，不冤枉正确历史）。

能力边界（答辩要老实说）：
  · 只判单键操作；transfer 这类多键操作被跳过（交给依赖图/不变式）。
  · 失败的写直接丢弃（保守）→ 可能漏判只在失败写里暴露的违规。
  · 历史太大时可能"未判定"。
"""

MAX_STEPS = 20000


def check(ops):
    """
    ops: list of dict，每条：
      {"proc":..,"op":"read"|"write","key":..,"value":..,"t0":..,"t1":..,"ok":bool}
      read 的 value 是读到的返回值；write 的 value 是写入值。
    返回 {"ok": bool|None, "reason": str, "counterexample": [...],
          "per_key": {...}, "steps": int, "skipped": int}
    """
    valid = [o for o in ops if o.get("op") in ("read", "write") and o.get("ok", True)]
    skipped = len(ops) - len(valid)

    # 按 key 分组
    groups = {}
    for o in valid:
        groups.setdefault(o["key"], []).append(o)

    total_steps = 0
    per_key = {}
    bad = None
    for key, group in groups.items():
        res = _check_one_key(group)
        per_key[key] = res
        total_steps += res["steps"]
        if res["ok"] is False:
            bad = (key, res)
            break
        if res["ok"] is None:
            bad = (key, res)
            break

    if bad is None:
        return {"ok": True, "reason": "每个键的子历史都存在合法串行顺序",
                "counterexample": None, "per_key": per_key,
                "steps": total_steps, "skipped": skipped}
    key, res = bad
    return {"ok": res["ok"],
            "reason": "键 %r 的操作序列找不到合法串行顺序：%s" % (key, res["reason"]),
            "counterexample": res.get("counterexample"),
            "per_key": per_key, "steps": total_steps, "skipped": skipped}


def _check_one_key(ops):
    """单键：回溯搜索一个尊重实时顺序的串行顺序，使每个读返回最近写的值。"""
    ops = sorted(ops, key=lambda o: (o["t0"], o["t1"]))
    n = len(ops)
    # 读操作：value 是返回值；写操作：value 是写入值
    writes = {i for i, o in enumerate(ops) if o["op"] == "write"}
    initial = None  # 未写过的键读出来视为 None（不存在）

    steps = [0]
    result = {"ok": None}

    def realtime_ok(order, candidate):
        # candidate 要排在 order 末尾之后：所有 t1 <= candidate.t0 的已执行操作必须已在 order 里
        ct0 = ops[candidate]["t0"]
        for i, o in enumerate(ops):
            if i in order:
                continue
            if o["t1"] < ct0:   # 严格早于 candidate 调用 → 必须先执行
                return False
        return True

    def last_write_value(order):
        for i in reversed(order):
            if i in writes:
                return ops[i]["value"]
        return initial

    def search(order, remaining):
        if result["ok"] is not None or result.get("aborted"):
            return
        steps[0] += 1
        if steps[0] > MAX_STEPS:
            # 步数超限 → 未判定（aborted 向上传播，绝不硬判违规）
            result["aborted"] = True
            result["ok"] = None
            result["reason"] = "搜索步数超上限，未判定"
            return
        if not remaining:
            # 全部排完，验证每个读
            for pos, i in enumerate(order):
                if ops[i]["op"] == "read":
                    expected = initial
                    for j in order[:pos]:
                        if j in writes:
                            expected = ops[j]["value"]
                    if ops[i]["value"] != expected:
                        return
            result["ok"] = True
            result["reason"] = "存在合法串行顺序"
            return
        # 候选：未执行且实时顺序允许的
        cands = [i for i in remaining if realtime_ok(order, i)]
        for i in cands:
            # 提前剪枝：如果 i 是读，看当前最近写是否匹配（不匹配这条分支一定死）
            if ops[i]["op"] == "read":
                if last_write_value(order) != ops[i]["value"]:
                    continue
            search(order + [i], remaining - {i})
            if result["ok"] is not None or result.get("aborted"):
                return
        if result.get("aborted"):
            return
        # 所有候选都试过（含被剪枝跳过的）仍没找到合法顺序 → 不可线性化
        result["ok"] = False
        result["reason"] = "所有排列都至少有一个读返回了错误的值"
        result["counterexample"] = _find_counterexample(ops)

    search([], set(range(n)))
    result["steps"] = steps[0]
    return result


def _find_counterexample(ops):
    """找一对最容易讲清的反例：一条写成功返回 → 之后发起的读却读到别的值。"""
    for w in ops:
        if w["op"] != "write" or not w.get("ok", True):
            continue
        for r in ops:
            if r["op"] != "read" or not r.get("ok", True):
                continue
            if r["t0"] > w["t1"] and r["value"] != w["value"]:
                # 检查中间是否有更近的写覆盖了 w（有覆盖就不是反例）
                covered = False
                for w2 in ops:
                    if w2["op"] == "write" and w2["t1"] <= r["t0"] and w2["t0"] >= w["t1"]:
                        if w2["value"] == r["value"]:
                            covered = True
                            break
                if not covered:
                    return [w, r]
    return None


def explain(res):
    """把判定压成人类可读的几行（报告 / evidence 里贴的就是它）"""
    lines = []
    if res["ok"] is True:
        lines.append("可线性化 √  （存在尊重实时顺序的串行顺序，每个读都返回正确值）")
    elif res["ok"] is False:
        lines.append("不可线性化 ×  （" + res["reason"] + "）")
        ce = res.get("counterexample")
        if ce and len(ce) == 2:
            w, r = ce
            lines.append("  反例（这一对操作不可能同时成立）：")
            lines.append("    ① %s write(%s)=%s  t[%s,%s] OK" % (
                w["proc"], w["key"], w["value"], w["t0"], w["t1"]))
            lines.append("    ② %s read(%s)->%s  t[%s,%s] OK" % (
                r["proc"], r["key"], r["value"], r["t0"], r["t1"]))
            lines.append("  理由：①已返回成功，②在它之后才发起，①必须排在②前；"
                         "那么②必须读到 %s，却读到 %s —— 违反实时顺序。" % (
                             w["value"], r["value"]))
    else:
        lines.append("未判定 ?  （" + res["reason"] + "）")
    lines.append("  跳过 %d 个失败/多键操作；搜索 %d 步" % (res["skipped"], res["steps"]))
    return "\n".join(lines)
