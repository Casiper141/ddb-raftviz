# -*- coding: utf-8 -*-
"""
persist.py · 任期 / 投票 / 日志落盘
====================================
对应课件第七章：WAL「先记账，再改账」。

Raft 规定三样必须落盘，否则安全性直接破：
  ① currentTerm   重启后可能同任期投两次票 → 脑裂
  ② votedFor      同上
  ③ log[]         已提交的日志会丢

当前实现：整体快照 + 原子替换（写临时文件 → fsync → os.replace）。
简单正确，代价是每次重写全量（O(日志长度)）。
【扩充项】可换成追加式 WAL：只 append 一条，重启重放，写放大 O(1)。
"""

import json
import os


class Persister:
    """一个节点一份持久化状态：{"term": T, "voted_for": "n1", "log": [[term, cmd], ...]}"""

    def __init__(self, path):
        self.path = path
        d = os.path.dirname(path)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        self.writes = 0
        self.reads = 0

    def load(self):
        self.reads += 1
        if not os.path.exists(self.path):
            return {"term": 0, "voted_for": None, "log": []}
        with open(self.path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {"term": int(data.get("term", 0)),
                "voted_for": data.get("voted_for"),
                "log": [[int(t), cmd] for t, cmd in data.get("log", [])]}

    def save(self, term, voted_for, log):
        """原子写：临时文件 → fsync → os.replace（Windows/POSIX 都原子）"""
        self.writes += 1
        data = {"term": int(term), "voted_for": voted_for,
                "log": [[int(t), cmd] for t, cmd in log]}
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False, sort_keys=True))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)

    def exists(self):
        return os.path.exists(self.path)
