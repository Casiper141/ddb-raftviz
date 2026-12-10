# -*- coding: utf-8 -*-
"""
raft.py · Raft 核心：三角色 / 任期 / 选举 / 日志复制 / 提交规则 / ReadIndex
=============================================================================
对应课件第三章：
  D4 三角色+任期 / D6 超时随机化 / D7 复制五步 / D8 prevLogIndex+prevLogTerm
  与 nextIndex 回退 / D10 只提交当前任期条目（Figure 8）/ D11 ReadIndex /
  D12 分区行为 / C3 多数派 2f+1

★ 教科书理论 vs 本实现 的字段对照（答辩必问"为什么代码比课本多字段"）：
  ┌─────────────────────┬──────────────────────────┬─────────────────────────────┐
  │ 消息                │ 教科书标准字段           │ 本实现额外加的字段及原因    │
  ├─────────────────────┼──────────────────────────┼─────────────────────────────┤
  │ RequestVote         │ term,candidate_id,       │ （无额外，完全一致）          │
  │                     │ last_log_index,last_log_ │                             │
  │                     │ term                     │                             │
  │ RequestVoteResp     │ term, vote_granted       │ （无额外）                    │
  │ AppendEntries       │ term,leader_id,          │ （无额外，完全一致）          │
  │                     │ prev_log_index,          │                             │
  │                     │ prev_log_term,entries,   │                             │
  │                     │ leader_commit            │                             │
  │ AppendEntriesResp   │ term, success            │ +match_index：让 Leader 直  │
  │                     │                          │  接知道 Follower 复制到第几  │
  │                     │                          │  条，不必再发一轮探测；这是 │
  │                     │                          │  工程优化，不改变协议语义    │
  │                     │                          │ +ctx：ReadIndex 的心跳带标  │
  │                     │                          │  签，回包时原路带回，用来识 │
  │                     │                          │  别"这轮心跳是为哪次读服务" │
  └─────────────────────┴──────────────────────────┴─────────────────────────────┘
  结论：额外字段都是"捎带已有信息"，没有破坏任何安全性保证。match_index 的值
  Follower 本来就有（它的日志长度），只是课本让 Leader 自己重新探测，我们让
  它顺带带回来 —— 等价但少一轮消息。

★ 整个文件里"分布式"只体现在四行（答辩最爱问"多数派交集体现在哪一行"）：
    len(self.votes) >= self.majority()        ← 选举：多数派交集
    self.term_at(prev_index) == prev_term     ← 复制：日志一致性检查
    self.next_index[peer] = max(1, ... - 1)   ← 复制：不匹配就回退重试
    self.log[n - 1][0] == self.term           ← 安全：只提交当前任期条目

日志索引是【1 基】的：log[0] 是第 1 条。term_at(0) 恒为 0（哨兵）。
"""

import os
import random
import shutil
import tempfile

from .kv import KV
from .persist import Persister
from .sim import Network, Scheduler

ELECTION_TIMEOUT_MIN = 8        # 每个节点【独立】随机 8~16，不随机 → 选票分裂
ELECTION_TIMEOUT_MAX = 16
HEARTBEAT_PERIOD = 3            # 心跳周期，必须远小于选举超时

FOLLOWER, CANDIDATE, LEADER = "follower", "candidate", "leader"


# ============================================================
# 消息构造（都是普通 dict → 可被 json.dumps，Network 会真校一遍）
# ============================================================
def msg_request_vote(term, cid, last_index, last_term):
    # 教科书 RequestVote 字段，一个不多一个不少
    return {"kind": "RequestVote", "term": term, "candidate_id": cid,
            "last_log_index": last_index, "last_log_term": last_term}


def msg_request_vote_resp(term, nid, granted):
    # 教科书 RequestVoteResp：term + vote_granted
    return {"kind": "RequestVoteResp", "term": term, "from": nid,
            "vote_granted": granted}


def msg_append(term, leader_id, prev_index, prev_term, entries, leader_commit, ctx=None):
    # 教科书 AppendEntries 字段全齐；ctx 是 ReadIndex 用的标签（工程额外）
    m = {"kind": "AppendEntries", "term": term, "leader_id": leader_id,
         "prev_log_index": prev_index, "prev_log_term": prev_term,
         "entries": [[int(t), cmd] for t, cmd in entries],
         "leader_commit": leader_commit}
    if ctx is not None:
        m["ctx"] = ctx
    return m


def msg_append_resp(term, nid, success, match_index, ctx=None):
    # 教科书 AppendEntriesResp：term + success
    # 工程额外 +match_index（让 Leader 省一轮探测）+ctx（ReadIndex 标签原路带回）
    m = {"kind": "AppendEntriesResp", "term": term, "from": nid,
         "success": bool(success), "match_index": int(match_index)}
    if ctx is not None:
        m["ctx"] = ctx
    return m


# ============================================================
# 一个节点
# ============================================================
class RaftNode:
    def __init__(self, nid, peers, net, persister, node_index, seed=42, kv=None,
                 on_event=None):
        self.nid = nid
        self.peers = list(peers)
        self.net = net
        self.store = persister
        self._on_event = on_event or (lambda e: None)
        # 每个节点独立随机源。用数字派生不用字符串（str 的 hash 每进程不同 → 破坏确定性）
        self.rng = random.Random(seed * 1000 + int(node_index))

        # ---- 持久化状态（先落盘再改内存，见 persist.py）----
        saved = self.store.load()
        self.term = saved["term"]
        self.voted_for = saved["voted_for"]
        self.log = saved["log"]              # [[term, cmd], ...] 1 基

        # ---- 易失状态（重启后可重建，不需要落盘）----
        self.role = FOLLOWER
        self.commit_index = 0
        self.last_applied = 0
        self.sm = kv if kv is not None else KV()
        self.votes = set()
        self.next_index = {}
        self.match_index = {}
        self.read_seq = 0
        self.pending_reads = {}              # seq -> {"index","acks","term","done","ok"}
        self.next_heartbeat = 0
        self.deadline = 0
        self.timeout_span = ELECTION_TIMEOUT_MAX
        self.reset_election_timer(0)

    def _emit(self, **kw):
        self._on_event({"t": self.net.t, "node": self.nid, **kw})

    # ---------- 小工具 ----------
    def majority(self):
        """n//2 + 1：3 台要 2 票，5 台要 3 票（注意是 > n//2，不是 >= n//2）"""
        return len(self.peers) // 2 + 1

    def others(self):
        return [p for p in self.peers if p != self.nid]

    def last_log_index(self):
        return len(self.log)

    def last_log_term(self):
        return self.log[-1][0] if self.log else 0

    def term_at(self, index):
        """第 index 条的任期（1 基）；index==0 是哨兵，任期记 0"""
        return self.log[index - 1][0] if index >= 1 else 0

    def reset_election_timer(self, now):
        # 每次重置都重新抽一次随机值；同时记住抽到的总时长，
        # 让界面能显示「剩 X / 共 S」，而不是一个看不懂的绝对 tick
        self.timeout_span = self.rng.randint(ELECTION_TIMEOUT_MIN, ELECTION_TIMEOUT_MAX)
        self.deadline = now + self.timeout_span

    # ---------- 持久化：全部是"先写盘，再改内存"（WAL 顺序）----------
    def set_term(self, new_term):
        self.store.save(new_term, None, self.log)   # 先落盘
        self.term = new_term                        # 再改内存
        self.voted_for = None

    def set_vote(self, candidate):
        self.store.save(self.term, candidate, self.log)
        self.voted_for = candidate

    def _persist_log(self, new_log):
        self.store.save(self.term, self.voted_for, new_log)
        self.log = new_log

    def _append_local(self, entries):
        new_log = list(self.log) + [[int(t), cmd] for t, cmd in entries]
        self._persist_log(new_log)
        # Leader 自己一定复制到了最新 → match_index 跟着日志长度走（之前漏更会导致
        # advance_commit 数多数派时把自己算成 0，commit 推不动）
        self.match_index[self.nid] = len(new_log)
        return len(new_log)

    def _truncate_to(self, keep):
        self._persist_log(list(self.log[:keep]))

    # ---------- 定时器 ----------
    def tick(self, now):
        if self.role == LEADER:
            if now >= self.next_heartbeat:
                self.next_heartbeat = now + HEARTBEAT_PERIOD
                self.broadcast(now)          # 心跳 = 空的 AppendEntries
        elif now >= self.deadline:
            self.start_election(now)

    # ========================================================
    # 消息分发
    # ========================================================
    def handle(self, src, msg, now):
        kind = msg.get("kind")
        # 看到更大的任期 → 立刻降级 follower 并清投票（先落盘）
        if int(msg.get("term", 0)) > self.term:
            self.follow(msg["term"], now)
        if kind == "RequestVote":
            self.on_request_vote(msg, now)
        elif kind == "RequestVoteResp":
            self.on_request_vote_resp(msg, now)
        elif kind == "AppendEntries":
            self.on_append_entries(msg, now)
        elif kind == "AppendEntriesResp":
            self.on_append_entries_resp(msg, now)

    def follow(self, new_term, now):
        if new_term > self.term:
            self.set_term(new_term)
        old = self.role
        self.role = FOLLOWER
        self.votes = set()
        self.pending_reads = {k: v for k, v in self.pending_reads.items() if v.get("done")}
        self.reset_election_timer(now)
        if old != FOLLOWER:
            self._emit(kind="role_change", role=FOLLOWER)

    # ========================================================
    # 【选主】
    # ========================================================
    def start_election(self, now):
        self.role = CANDIDATE
        self._emit(kind="role_change", role=CANDIDATE)
        self.set_term(self.term + 1)             # 新朝代
        self.set_vote(self.nid)                  # 先投自己，并落盘
        self.votes = {self.nid}
        self.reset_election_timer(now)           # 再次随机化，避免两个候选人同步超时
        for p in self.others():
            self.net.send(self.nid, p, msg_request_vote(
                self.term, self.nid, self.last_log_index(), self.last_log_term()))
        self._emit(kind="act", note="选举倒计时归零 → 任期升到 %d，投自己一票，向 %s 广播 RequestVote"
                   % (self.term, "/".join(self.others())))

    def on_request_vote(self, msg, now):
        if msg["term"] < self.term:
            self._emit(kind="act", note="不投票：%s 的任期 %s 比我的 %s 小（过期候选人）"
                       % (msg["candidate_id"], msg["term"], self.term))
            self.net.send(self.nid, msg["candidate_id"],
                          msg_request_vote_resp(self.term, self.nid, False))
            return
        # 选举限制：日志不旧才能当选（堵"选出缺数据的新主"）
        my = (self.last_log_term(), self.last_log_index())
        theirs = (msg["last_log_term"], msg["last_log_index"])
        up_to_date = theirs >= my
        can_vote = self.voted_for in (None, msg["candidate_id"])
        granted = bool(up_to_date and can_vote)
        if granted:
            self.set_vote(msg["candidate_id"])   # 先落盘再回包（断电也不会投两次）
            self.reset_election_timer(now)
            self._emit(kind="act", note="投票给 %s（对方日志 %s@T%s 不旧于我 %s@T%s），并重置自己的选举倒计时"
                       % (msg["candidate_id"], msg["last_log_index"], msg["last_log_term"],
                          my[1], my[0]))
        elif not up_to_date:
            self._emit(kind="act", note="拒绝投票：%s 的日志 %s@T%s 比我的 %s@T%s 旧"
                       % (msg["candidate_id"], msg["last_log_index"], msg["last_log_term"],
                          my[1], my[0]))
        else:
            self._emit(kind="act", note="拒绝投票：本任期已经把票投给了 %s" % self.voted_for)
        self.net.send(self.nid, msg["candidate_id"],
                      msg_request_vote_resp(self.term, self.nid, granted))

    def on_request_vote_resp(self, msg, now):
        if self.role != CANDIDATE or msg["term"] != self.term:
            return
        if msg["vote_granted"]:
            self.votes.add(msg["from"])
            self._emit(kind="act", note="收到 %s 的票 → 当前 %d/%d 票"
                       % (msg["from"], len(self.votes), self.majority()))
            if len(self.votes) >= self.majority():      # 多数派交集
                self.become_leader(now)

    def become_leader(self, now):
        self.role = LEADER
        self._emit(kind="role_change", role=LEADER)
        self.next_index = {p: self.last_log_index() + 1 for p in self.peers}
        # match_index 一开始只能填 0：不知道 Follower 复制到哪了，
        # 填成自己长度 = 凭空宣布多数派已有 → commitIndex 会跳到底（安全性破）
        self.match_index = {p: 0 for p in self.peers}
        self.match_index[self.nid] = self.last_log_index()
        self.next_heartbeat = now + HEARTBEAT_PERIOD
        # 追加一条 noop：把"前任期未提交的条目"安全地连带提交掉
        self._append_local([[self.term, KV.noop()]])
        self._emit(kind="act", note="票数达到多数派 %d/%d → 当选 Leader，追加一条 noop 并立即广播心跳"
                   % (len(self.votes), self.majority()))
        self.broadcast(now)

    # ========================================================
    # 【日志复制】
    # ========================================================
    def broadcast(self, now, ctx=None):
        for p in self.others():
            self._send_append(p, now, ctx)

    def _send_append(self, peer, now, ctx=None):
        nxt = self.next_index.get(peer, self.last_log_index() + 1)
        prev_index = max(0, nxt - 1)
        self.net.send(self.nid, peer, msg_append(
            self.term, self.nid, prev_index, self.term_at(prev_index),
            self.log[prev_index:], self.commit_index, ctx))

    def on_append_entries(self, msg, now):
        leader = msg["leader_id"]
        if msg["term"] < self.term:          # 老 Leader 的指令，不认
            self._emit(kind="act", note="拒绝 %s 的 AppendEntries：它的任期 %s 比我的 %s 小（分区里的旧主）"
                       % (leader, msg["term"], self.term))
            self.net.send(self.nid, leader, msg_append_resp(self.term, self.nid, False, 0))
            return
        if self.role != FOLLOWER:
            self.role = FOLLOWER
            self.votes = set()
            self._emit(kind="role_change", role=FOLLOWER)
        self.reset_election_timer(now)       # 收到心跳 → 重置超时
        self._emit(kind="act", note="收到 Leader %s 的消息 → 选举倒计时重置为 %d（本轮随机抽到）"
                   % (leader, self.timeout_span))

        prev_index, prev_term = msg["prev_log_index"], msg["prev_log_term"]
        # 一致性检查：你说的"前一条"和我自己的日志对得上吗？
        if prev_index > self.last_log_index() or self.term_at(prev_index) != prev_term:
            self._emit(kind="act", note="前序检查失败：要求第 %s 条是 T%s，我这里是 T%s（共 %s 条）→ 回 success=false，请求回退"
                       % (prev_index, prev_term, self.term_at(prev_index), self.last_log_index()))
            self.net.send(self.nid, leader,
                          msg_append_resp(self.term, self.nid, False, 0, msg.get("ctx")))
            return

        matched = self._merge_entries(prev_index, msg["entries"])
        new_commit = min(msg["leader_commit"], matched)
        if new_commit > self.commit_index:
            self.commit_index = new_commit
            self.apply_committed()
        self._emit(kind="act", note="前序检查通过 → 合并后日志 %d 条，commit 推进到 %d"
                   % (matched, self.commit_index))
        self.net.send(self.nid, leader,
                      msg_append_resp(self.term, self.nid, True, matched, msg.get("ctx")))

    def _merge_entries(self, prev_index, entries):
        """冲突处理：遇任期不同就把后缀丢掉改成 Leader 的；空心跳永远不截断。"""
        if not entries:
            return self.last_log_index()
        new_log = list(self.log[:prev_index])
        truncated = False
        for i, (t, cmd) in enumerate(entries):
            idx = prev_index + i + 1
            if idx <= len(self.log) and self.log[idx - 1][0] == t:
                new_log.append(list(self.log[idx - 1]))
                continue
            truncated = True
            new_log.append([int(t), cmd])
        if truncated or len(new_log) != len(self.log):
            self._persist_log(new_log)
        return len(new_log)

    def on_append_entries_resp(self, msg, now):
        if self.role != LEADER or msg["term"] != self.term:
            return
        peer = msg["from"]
        if msg["success"]:
            self.match_index[peer] = max(self.match_index.get(peer, 0), msg["match_index"])
            self.next_index[peer] = self.match_index[peer] + 1
            self._emit(kind="act", note="收到 %s 回执：它已复制到第 %d 条"
                       % (peer, self.match_index[peer]))
            self.advance_commit()
            ctx = msg.get("ctx")
            if ctx is not None and ctx in self.pending_reads:
                self.pending_reads[ctx]["acks"].add(peer)
                self._maybe_finish_read(ctx)
        else:
            # 回退：不匹配就 next_index 减 1 重试（真实系统会按冲突任期跳跃加速）
            self.next_index[peer] = max(1, self.next_index.get(peer, 1) - 1)
            self._emit(kind="act", note="%s 回执失败 → nextIndex 回退到 %d，重新发一次"
                       % (peer, self.next_index[peer]))
            self._send_append(peer, now, msg.get("ctx"))

    def advance_commit(self):
        """
        D10 / Figure 8：Leader 只能提交【当前任期】的条目。
        旧任期条目即使被多数派复制，也可能被后续任期覆盖 → 不能直接提交。
        旧任期条目靠当前任期的新条目（当选时那条 noop）被多数派确认后"连带提交"。
        """
        n = self.last_log_index()
        while n > self.commit_index:
            if self.log[n - 1][0] != self.term:
                n -= 1
                continue
            count = 1 + sum(1 for p in self.others()
                            if self.match_index.get(p, 0) >= n)
            if count >= self.majority():      # 多数派交集，第二次出现
                self.commit_index = n
                self.apply_committed()
                self._emit(kind="commit", index=n)
                return
            n -= 1

    def apply_committed(self):
        """按顺序、幂等地应用到状态机"""
        while self.last_applied < self.commit_index:
            self.sm.apply(self.log[self.last_applied][1])
            self.last_applied += 1

    # ========================================================
    # 【客户端入口】写 + 两种读
    # ========================================================
    def append_command(self, cmd):
        if self.role != LEADER:
            return None
        idx = self._append_local([[self.term, cmd]])     # ① 追加（先落盘）
        self.broadcast(self.net.t)                        # ② 广播
        self.advance_commit()                             # ③ 数到多数派就标记提交
        return idx

    def read_index(self):
        """
        D11 ReadIndex（线性一致读）：
          ① 记 read_index = commit_index
          ② 向多数派发一轮心跳
          ③ 收到多数派 ack 且自己还是当前任期 Leader → 确认仍是主
          ④ last_applied >= read_index 才允许返回
        少了 ②③ 就是"裸 Leader 读"：分区里的旧 Leader 会返回旧值。
        """
        if self.role != LEADER:
            return None
        self.read_seq += 1
        seq = self.read_seq
        self.pending_reads[seq] = {"index": self.commit_index, "acks": {self.nid},
                                   "term": self.term, "done": False, "ok": False}
        self.broadcast(self.net.t, ctx=seq)
        self._maybe_finish_read(seq)
        return seq

    def _maybe_finish_read(self, seq):
        r = self.pending_reads.get(seq)
        if not r or r["done"]:
            return
        if self.role != LEADER or self.term != r["term"]:
            r["done"], r["ok"] = True, False
            return
        if len(r["acks"]) >= self.majority() and self.last_applied >= r["index"]:
            r["done"], r["ok"] = True, True

    def read_state(self, seq):
        r = self.pending_reads.get(seq)
        if not r:
            return "failed"
        if not r["done"]:
            return "pending"
        return "ok" if r["ok"] else "failed"

    # ---------- 给可视化 / 测试用的状态快照 ----------
    def snapshot(self):
        return {
            "role": self.role,
            "term": self.term,
            "deadline": self.deadline,            # 本节点本次随机到的选举超时点（可视化用）
            "timeout_span": self.timeout_span,    # 本轮随机抽到的总时长，界面显示"剩 X / 共 S"
            "next_heartbeat": self.next_heartbeat,  # Leader 的下次心跳点
            "voted_for": self.voted_for,
            "commit_index": self.commit_index,
            "last_applied": self.last_applied,
            "log_len": len(self.log),
            "log": [[t, c] for t, c in self.log],
            "match": dict(self.match_index),
            "next": dict(self.next_index),
            "sm": self.sm.snapshot(),
            "rejected": self.sm.rejected,
        }


# ============================================================
# 集群（网络 + 调度器 + 节点，对外提供故障注入与状态快照）
# ============================================================
class Cluster:
    def __init__(self, ids, seed=42, initial=None, delay=1, store_dir=None):
        self.ids = list(ids)
        self.seed = seed
        self.initial = dict(initial or {})
        self.net = Network(delay=delay)
        self.store_dir = store_dir or tempfile.mkdtemp(prefix="raftviz-")
        self.nodes = {}
        for idx, nid in enumerate(self.ids):
            self.nodes[nid] = self._make_node(nid, idx)
        self.sched = Scheduler(self.net, self.nodes, self.ids)

    def _make_node(self, nid, idx):
        path = os.path.join(self.store_dir, "%s.json" % nid)
        return RaftNode(nid, self.ids, self.net, Persister(path), idx,
                        seed=self.seed, kv=KV(self.initial),
                        on_event=self.net.events.append)

    @property
    def t(self):
        return self.net.t

    def step(self):
        self.sched.step()

    def run_for(self, ticks):
        self.sched.run_for(ticks)

    def run_until(self, pred, max_ticks=300):
        return self.sched.run_until(pred, max_ticks)

    # ---------- 观察 ----------
    def alive(self):
        return [nid for nid in self.ids if nid not in self.net.dead]

    def leaders(self, group=None):
        g = self.ids if group is None else group
        return [nid for nid in g
                if nid not in self.net.dead and self.nodes[nid].role == LEADER]

    def leader(self, group=None):
        ls = self.leaders(group)
        return self.nodes[ls[0]] if ls else None

    def logs(self, group=None):
        g = self.ids if group is None else group
        return {nid: [list(e) for e in self.nodes[nid].log]
                for nid in g if nid not in self.net.dead}

    def logs_identical(self, group=None):
        ls = list(self.logs(group).values())
        return all(x == ls[0] for x in ls) if ls else False

    def snapshot(self, since_event=-1):
        """给前端的完整状态快照"""
        nodes = {}
        for nid in self.ids:
            s = self.nodes[nid].snapshot()
            s["dead"] = nid in self.net.dead
            nodes[nid] = s
        return {
            "t": self.net.t,
            "seed": self.seed,
            "ids": self.ids,
            "nodes": nodes,
            "leader": (self.leaders() or [None])[0],
            "leaders": self.leaders(),
            "dead": sorted(self.net.dead),
            "partitions": [[sorted(a), sorted(b)] for a, b in self.net._parts],
            "stats": {"sent": self.net.sent, "dropped": self.net.dropped,
                      "delivered": self.net.delivered},
            "inflight": self.net.inflight(),      # 还在路上、尚未送达的消息
            "events": self.net.snapshot_events(since_event),
        }

    # ---------- 故障注入 ----------
    def crash(self, nid):
        self.net.crash(nid)

    def restart(self, nid):
        """重启：内存对象丢掉，从磁盘重建"""
        self.net.recover(nid)
        idx = self.ids.index(nid)
        self.nodes[nid] = self._make_node(nid, idx)

    def partition(self, a, b):
        self.net.partition(a, b)

    def heal(self):
        self.net.heal()

    def cleanup(self):
        shutil.rmtree(self.store_dir, ignore_errors=True)
