# -*- coding: utf-8 -*-
"""
kv.py · 确定性状态机
====================
对应课件第三章 Slide 7：状态机复制的前提是"状态机必须确定性"。
这里没有 time、没有 random、没有无序迭代 —— 三台机器重放同一份日志，
必然得到同一个状态。

支持的命令：
  {"op":"put","key":k,"value":v}
  {"op":"delete","key":k}
  {"op":"transfer","from":a,"to":b,"amount":n}   # 多键原子，余额不足整条拒绝
  {"op":"noop"}                                    # Leader 当选时追加，用于连带提交
"""


class KV:
    def __init__(self, initial=None):
        self.data = dict(initial or {})
        self.rejected = 0       # 被业务规则拒绝的命令数（可观测点）

    def apply(self, cmd):
        """按 cmd 改状态。必须幂等：同一条日志重放多次结果一样。"""
        op = cmd.get("op")
        if op == "put":
            self.data[cmd["key"]] = cmd["value"]
            return {"ok": True}
        if op == "delete":
            self.data.pop(cmd["key"], None)
            return {"ok": True}
        if op == "transfer":
            a, b, n = cmd["from"], cmd["to"], cmd["amount"]
            if self.data.get(a, 0) >= n:
                self.data[a] = self.data.get(a, 0) - n
                self.data[b] = self.data.get(b, 0) + n
                return {"ok": True}
            self.rejected += 1
            return {"ok": False, "reason": "insufficient_funds"}
        if op == "noop":
            return {"ok": True}
        self.rejected += 1
        return {"ok": False, "reason": "unknown_op"}

    def get(self, key):
        return self.data.get(key)

    def snapshot(self):
        return dict(self.data)

    @staticmethod
    def noop():
        return {"op": "noop"}

    @staticmethod
    def put(key, value):
        return {"op": "put", "key": key, "value": value}

    @staticmethod
    def delete(key):
        return {"op": "delete", "key": key}

    @staticmethod
    def transfer(frm, to, amount):
        return {"op": "transfer", "from": frm, "to": to, "amount": amount}
