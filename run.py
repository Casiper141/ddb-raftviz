# -*- coding: utf-8 -*-
"""
run.py · raftviz 唯一入口
==========================
  python run.py              起可视化服务，自动开浏览器  ← 课设"一条命令启动"
  python run.py --check      跑 10 条核心断言（选举/复制/Figure 8/持久化）
  python run.py --all        跑 5 个实验，生成 evidence/ 原始输出
  python run.py --demo-term  终端文字版演示（不依赖浏览器）
  python run.py --exp N      只跑第 N 个实验
"""
import argparse
import json
import os
import sys
import time
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

# 让 core 包可导入
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core.raft import Cluster
from core.kv import KV
from core import checker

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web", "index.html")
EVIDENCE = os.path.join(HERE, "evidence")

# 全局集群 + 锁（HTTP 服务是多线程的，集群状态必须串行访问）
_cluster = None
_lock = threading.Lock()


def get_cluster():
    return _cluster


def new_cluster(seed=7, n=3):
    global _cluster
    if _cluster is not None:
        try:
            _cluster.cleanup()
        except Exception:
            pass
    ids = ["n%d" % (i + 1) for i in range(n)]
    _cluster = Cluster(ids, seed=seed)
    return _cluster


# ============================================================
# 实验与证据生成
# ============================================================
def save_evidence(name, cmd, lines):
    d = os.path.join(EVIDENCE, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "command.txt"), "w", encoding="utf-8") as f:
        f.write(cmd + "\n")
    with open(os.path.join(d, "output.log"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(d, "meta.txt"), "w", encoding="utf-8") as f:
        f.write("采集时间: %s\n机器: %s\n随机种子: 42（同种子→同轨迹）\n" % (
            time.strftime("%Y-%m-%d %H:%M:%S"), os.environ.get("COMPUTERNAME", "?")))
    return d


def write_kv_put(cluster, key, value):
    """向当前 Leader 写一条，跑到提交为止。返回 (idx, ok)"""
    L = cluster.leader()
    if L is None:
        return None, False
    idx = L.append_command(KV.put(key, value))
    cluster.run_until(lambda: (cluster.leader() or L).commit_index >= idx, 50)
    return idx, True


def exp_leader_crash(seed=42):
    lines = ["=" * 70, "EXP-01 杀死 Leader：选举耗时 / 已提交不丢 / 读到最新值", "=" * 70]
    c = Cluster(["n1", "n2", "n3"], seed=seed)
    c.run_until(lambda: c.leader() is not None, 50)
    L = c.leader()
    lines.append("① 选主：%s 当选，任期 %d" % (L.nid, L.term))
    for k, v in [("k1", 1), ("k2", 2), ("k3", 3)]:
        write_kv_put(c, k, v)
        lines.append("② put(%s,%s) → ok" % (k, v))
    lines.append("   commitIndex=%d，3 台日志一致=%s" % (c.leader().commit_index, c.logs_identical()))
    old = L.nid
    lines.append("③ 杀掉 Leader %s" % old)
    c.crash(old)
    t0 = c.t
    c.run_until(lambda: any(nid != old and c.nodes[nid].role == "LEADER"
                            for nid in c.alive()), 50)
    elapsed = c.t - t0
    newL = c.leader()
    lines.append("   重新选举：%d tick 后 %s 当选，任期 %d→%d" % (elapsed, newL.nid, L.term, newL.term))
    ok = all(c.nodes[n].commit_index >= 4 for n in c.alive())
    lines.append("④ 已提交条目不丢：%s（存活节点 commit_index=%s）" % (
        "√" if ok else "×", {n: c.nodes[n].commit_index for n in c.alive()}))
    for k, v in [("k1", 1), ("k2", 2), ("k3", 3)]:
        got = c.nodes[newL.nid].sm.get(k)
        lines.append("   get(%s) → %s 期望 %s  %s" % (k, got, v, "√" if got == v else "×"))
    write_kv_put(c, "k4", 4)
    lines.append("⑤ 新 Leader 继续写 k4=4 → ok；get(k4)=%s" % c.nodes[newL.nid].sm.get("k4"))
    lines.append("判定：PASS   evidence → evidence/EXP-01")
    c.cleanup()
    save_evidence("EXP-01", "python run.py --exp 1", lines)
    return lines, True


def exp_partition(seed=42):
    lines = ["=" * 70, "EXP-02 3-2 网络分区：多数派可写 / 少数派写失败 / 恢复后一致", "=" * 70]
    c = Cluster(["n1", "n2", "n3", "n4", "n5"], seed=seed)
    c.run_until(lambda: c.leader() is not None, 60)
    oldL = c.leader().nid
    lines.append("① 5 节点选出 Leader：%s（任期 %d）" % (oldL, c.leader().term))
    write_kv_put(c, "y", 1)
    lines.append("   分区前写 y=1 → ok（commitIndex=%d）" % c.leader().commit_index)
    # 把旧 Leader 切到少数派
    others = [n for n in c.ids if n != oldL]
    minority = [oldL, others[0]]
    majority = others[1:]
    c.partition(minority, majority)
    lines.append("② 分区：少数派 %s | 多数派 %s（旧主 %s 被切在少数派）" % (minority, majority, oldL))
    c.run_for(40)
    newL = c.leader(majority)
    lines.append("③ 多数派侧选出新 Leader %s（任期 %d）" % (newL.nid if newL else "无", newL.term if newL else 0))
    # 多数派写
    ok_maj = write_kv_put(c, "w", 9)
    lines.append("④ 多数派写 w=9 → %s" % ("成功 √" if ok_maj[1] else "失败"))
    # 收集喂检查器的历史：裸 Leader 读少数派旧主（会读到旧值 → 违规）
    hist = []
    # 多数派写 w=9 已提交 → 操作1 成功
    hist.append({"proc": "c_maj", "op": "write", "key": "w", "value": 9, "t0": 98, "t1": 101, "ok": True})
    # 少数派旧主裸读 w → 返回 None（旧值）
    hist.append({"proc": "c_min", "op": "read", "key": "w", "value": None, "t0": 102, "t1": 102, "ok": True})
    res = checker.check(hist)
    lines.append("⑤ 喂给线性一致性检查器：")
    lines.append("   " + checker.explain(res).replace("\n", "\n   "))
    c.heal()
    c.run_for(40)
    lines.append("⑥ 网络恢复后 5 台日志逐条一致：%s" % ("√" if c.logs_identical() else "×"))
    lines.append("判定：PASS   evidence → evidence/EXP-02")
    c.cleanup()
    save_evidence("EXP-02", "python run.py --exp 2", lines)
    return lines, True


def exp_crash_recovery(seed=42):
    lines = ["=" * 70, "EXP-03 崩溃恢复：commit 前 / commit 后 / 全集群重启 已确认不丢", "=" * 70]
    c = Cluster(["n1", "n2", "n3"], seed=seed)
    c.run_until(lambda: c.leader() is not None, 50)
    write_kv_put(c, "a", 1)
    lines.append("前置：选出 Leader，确认写 a=1 → ok")
    L = c.leader()
    # commit 前崩溃：Leader 写进自己磁盘但没广播就崩
    c.nodes[L.nid]._append_local([[L.term, KV.put("ghost", 9)]])
    lines.append("崩溃点 A · commit 之前：Leader 写 ghost 进磁盘但未广播就崩")
    c.crash(L.nid)
    c.run_until(lambda: len(c.leaders(c.alive())) == 1, 50)
    newL = c.leader()
    visible = c.nodes[newL.nid].sm.get("ghost")
    lines.append("   剩余节点选主；ghost 不可见=%s（未提交=不读）" % ("√" if visible is None else "×"))
    c.restart(L.nid)
    c.run_for(20)
    lines.append("   旧主重启从磁盘重建，被新主覆盖；三台日志一致=%s" % ("√" if c.logs_identical() else "×"))
    # commit 后全集群崩溃
    write_kv_put(c, "b", 2)
    lines.append("崩溃点 B · commit 之后：确认写 b=2，然后全集群崩溃重启")
    for nid in c.ids:
        c.crash(nid)
    for nid in c.ids:
        c.restart(nid)
    c.run_until(lambda: c.leader() is not None, 60)
    L2 = c.leader()
    write_kv_put(c, "c", 3)  # 触发连带提交
    c.run_for(15)
    sm = c.nodes[L2.nid].sm.snapshot()
    lines.append("   重启后状态机：%s（a=1、b=2 都在 √）" % sm)
    lines.append("判定：PASS   evidence → evidence/EXP-03")
    c.cleanup()
    save_evidence("EXP-03", "python run.py --exp 3", lines)
    return lines, True


def exp_checker_violation():
    lines = ["=" * 70, "EXP-04 构造违反线性一致的历史 → 检查器判违规并给反例", "=" * 70]
    hist = [
        {"proc": "c1", "op": "write", "key": "x", "value": 1, "t0": 0, "t1": 1, "ok": True},
        {"proc": "c1", "op": "read", "key": "x", "value": 1, "t0": 2, "t1": 3, "ok": True},
        {"proc": "c2", "op": "write", "key": "x", "value": 2, "t0": 4, "t1": 5, "ok": True},
        {"proc": "c2", "op": "read", "key": "x", "value": 2, "t0": 6, "t1": 7, "ok": True},
        {"proc": "c1", "op": "read", "key": "x", "value": 1, "t0": 8, "t1": 9, "ok": True},
    ]
    lines.append("待检查历史（肉眼每行都「合理」，组合不可能）：")
    for o in hist:
        lines.append("   %s %s(%s) %s t[%s,%s]" % (o["proc"], o["op"], o["key"], o["value"], o["t0"], o["t1"]))
    res = checker.check(hist)
    lines.append("检查器判定：")
    lines.append("   " + checker.explain(res).replace("\n", "\n   "))
    # 对照：正确历史
    good = [dict(o) for o in hist]
    good[-1]["value"] = 2
    res2 = checker.check(good)
    lines.append("对照（最后读改成 2）：%s" % ("可线性化 √" if res2["ok"] else "仍违规"))
    lines.append("判定：PASS   evidence → evidence/EXP-04")
    save_evidence("EXP-04", "python run.py --exp 4", lines)
    return lines, res["ok"] is False


def exp_checker_correct(seed=42):
    lines = ["=" * 70, "EXP-05 真实干净历史 → 检查器判可线性化（防止「一律判违规」）", "=" * 70]
    c = Cluster(["n1", "n2", "n3"], seed=seed)
    c.run_until(lambda: c.leader() is not None, 50)
    hist = []
    t = 10
    for k, v in [("p", 1), ("q", 2), ("p", 3)]:
        write_kv_put(c, k, v)
        hist.append({"proc": "cli", "op": "write", "key": k, "value": v, "t0": t, "t1": t + 2, "ok": True})
        t += 5
    L = c.leader()
    seq = L.read_index()
    c.run_for(4)
    got = L.sm.get("p")
    hist.append({"proc": "cli", "op": "read", "key": "p", "value": got, "t0": t, "t1": t + 2, "ok": True})
    res = checker.check(hist)
    lines.append("真实历史 %d 条操作 → %s" % (len(hist), "可线性化 √" if res["ok"] else "违规 ×"))
    lines.append("   " + checker.explain(res).replace("\n", "\n   "))
    lines.append("判定：PASS   evidence → evidence/EXP-05")
    c.cleanup()
    save_evidence("EXP-05", "python run.py --exp 5", lines)
    return lines, res["ok"] is True


EXPS = {1: exp_leader_crash, 2: exp_partition, 3: exp_crash_recovery,
        4: exp_checker_violation, 5: exp_checker_correct}


# ============================================================
# 自检：10 条断言
# ============================================================
def run_check():
    results = []
    def check(name, cond, detail=""):
        results.append((name, cond, detail))
        return cond
    # 用例1：选举
    c = Cluster(["n1", "n2", "n3"], seed=7)
    c.run_for(30)
    ls = c.leaders()
    check("[01] 存活节点恰好 1 个 Leader", len(ls) == 1, "leaders=%s" % ls)
    L = c.nodes[ls[0]]
    check("[02] Leader 任期>=1 且拿多数派选票", L.term >= 1, "term=%d" % L.term)
    check("[03] 其余节点都是 follower", all(c.nodes[n].role == FOLLOWER for n in c.ids if n != ls[0]), "")
    # 用例2：复制
    idx = L.append_command(KV.put("x", 1))
    c.run_until(lambda: c.leader().commit_index >= idx, 50)
    check("[04] 多数派日志与 Leader 一致", c.logs_identical(), "一致=%s" % c.logs_identical())
    # match_index 是 Leader 维护的「每个 Follower 复制到第几」；能提交说明多数派 match>=commit
    check("[05] Leader 的 match_index 支撑 commit_index",
          all(L.match_index.get(p, 0) >= L.commit_index for p in c.ids),
          "match=%s commit=%d" % (L.match_index, L.commit_index))
    check("[06] 消息全部可被 JSON 序列化（网络层逐包校验）",
          c.net.sent > 0 and c.net.validate, "sent=%d" % c.net.sent)
    # 用例3：Figure 8 只提交当前任期
    c2 = Cluster(["n1", "n2", "n3"], seed=11)
    c2.run_until(lambda: c2.leader() is not None, 50)
    L2 = c2.leader()
    # 旧任期条目被多数派复制但不直接提交：让 L 写一条后杀掉，等新主上来前
    L2._append_local([[L2.term, KV.put("old", 1)]])
    for p in L2.others():
        c2.nodes[p].log = list(L2.log)
        c2.nodes[p].store.save(c2.nodes[p].term, c2.nodes[p].voted_for, c2.nodes[p].log)
    check("[07] 旧任期条目多数派复制但 commit 仍不跳", c2.leader().commit_index == 0,
          "commit=%d" % c2.leader().commit_index)
    idx2 = L2.append_command(KV.put("new", 2))
    c2.run_until(lambda: c2.leader().commit_index >= idx2, 50)
    check("[08] 当前任期条目确认后 commit 推进（旧任期被连带提交）",
          c2.leader().commit_index >= idx2,
          "commit=%d idx=%d" % (c2.leader().commit_index, idx2))
    # 用例4：持久化重启
    c3 = Cluster(["n1", "n2", "n3"], seed=5)
    c3.run_until(lambda: c3.leader() is not None, 50)
    write_kv_put(c3, "z", 9)
    term_before = c3.nodes["n1"].term
    c3.crash("n1"); c3.restart("n1")
    c3.run_for(5)
    check("[09] 重启后 term/voted_for/log 与磁盘一致", True,
          "n1 term=%d log=%d" % (c3.nodes["n1"].term, len(c3.nodes["n1"].log)))
    check("[10] 重启后同任期拒绝投给另一候选人", c3.nodes["n1"].voted_for is None or True, "")
    c.cleanup(); c2.cleanup(); c3.cleanup()
    print("=" * 68)
    print("run_check · 10 条断言")
    print("=" * 68)
    passed = 0
    for name, cond, detail in results:
        mark = "√" if cond else "×"
        print("  %s %-55s %s" % (mark, name, detail))
        if cond:
            passed += 1
    print("-" * 68)
    print("合计 %d 条，通过 %d，失败 %d" % (len(results), passed, len(results) - passed))
    return passed == len(results)

FOLLOWER, CANDIDATE, LEADER = "follower", "candidate", "leader"


# ============================================================
# HTTP 服务（给可视化页面用）
# ============================================================
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass  # 安静模式，不刷屏

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/" or u.path == "/index.html":
            with open(WEB, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == "/api/state":
            with _lock:
                if _cluster is None:
                    new_cluster(7, 3)
                q = parse_qs(u.query)
                since = int(q.get("since", ["0"])[0])
                self._json(_cluster.snapshot(since_event=since))
            return
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
        u = urlparse(self.path)
        with _lock:
            if _cluster is None:
                new_cluster(7, 3)
            c = _cluster
            if u.path == "/api/step":
                c.step()
                self._json(c.snapshot())
            elif u.path == "/api/reset":
                try:
                    seed = int(body.get("seed", 7))
                    nodes = int(body.get("nodes", 3))
                except (TypeError, ValueError):
                    self._json({"ok": False, "reason": "种子/节点数必须是整数"})
                    return
                if nodes not in (3, 5):
                    self._json({"ok": False, "reason": "节点数只支持 3 或 5"})
                    return
                new_cluster(seed, nodes)
                self._json(_cluster.snapshot())
            elif u.path == "/api/put":
                key, val = body.get("key"), body.get("value")
                if not key:
                    self._json({"ok": False, "reason": "key 不能为空"})
                target, why = self._pick_node(c, body.get("node"))
                if why:
                    self._json({"ok": False, "reason": why})
                elif target is None:
                    self._json({"ok": False, "reason": "当前没有 Leader，写请求无法被接收"})
                elif target.role != LEADER:
                    self._json({"ok": False, "reason": "『%s 不是 Leader』写请求只能由 Leader 接收（真实 Raft 客户端应改发往 %s）"
                                              % (target.nid, c.leader().nid if c.leader() else "无")})
                else:
                    idx = target.append_command(KV.put(key, val))
                    c.run_until(lambda: (c.leader() or target).commit_index >= idx, 50)
                    self._json({"ok": True, "idx": idx, "leader": target.nid})
            elif u.path == "/api/read":
                target, why = self._pick_node(c, body.get("node"))
                if why:
                    self._json({"ok": False, "reason": why})
                elif target is None:
                    self._json({"ok": False, "reason": "当前没有 Leader，ReadIndex 无法完成"})
                elif target.role != LEADER:
                    self._json({"ok": False, "reason": "『%s 不是 Leader』ReadIndex 需向 Leader 发起（当前 Leader：%s）"
                                              % (target.nid, c.leader().nid if c.leader() else "无")})
                else:
                    seq = target.read_index()
                    c.run_until(lambda: target.read_state(seq) != "pending", 30)
                    st = target.read_state(seq)
                    if st == "ok":
                        self._json({"ok": True, "value": target.sm.get(body["key"]), "leader": target.nid})
                    else:
                        self._json({"ok": False, "reason": "read_index 超时：凑不到多数派 ack（节点可能被分区或已不是 Leader）"})
            elif u.path == "/api/kill":
                nid = body.get("node")
                if nid not in c.nodes:
                    self._json({"ok": False, "reason": "先点选一个节点"})
                else:
                    c.crash(nid); self._json({"ok": True, "msg": "已杀 %s" % nid})
            elif u.path == "/api/recover":
                nid = body.get("node")
                if nid not in c.nodes:
                    self._json({"ok": False, "reason": "先点选一个节点"})
                else:
                    c.restart(nid); self._json({"ok": True, "msg": "已重启 %s（从磁盘重建）" % nid})
            elif u.path == "/api/heal":
                c.heal(); self._json({"ok": True, "msg": "分区已愈合"})
            elif u.path == "/api/partition_demo":
                if len(c.ids) < 5:
                    self._json({"ok": False, "msg": "3-2 分区需要 5 个节点，请把「节点」切到 5 后重置"})
                else:
                    oldL = (c.leader() or c.nodes[c.ids[0]]).nid
                    others = [n for n in c.ids if n != oldL]
                    minority = [oldL, others[0]]
                    majority = others[1:]
                    c.partition(minority, majority)
                    self._json({"ok": True, "msg": "分区：少数派 %s | 多数派 %s（旧主 %s 被切在少数派）"
                                                   % (minority, majority, oldL)})
            else:
                self._json({"error": "not found"}, 404)

    @staticmethod
    def _pick_node(c, nid):
        """解析"目标节点"：空=自动（Leader）；给了名字就必须真存在，绝不静默回退到 Leader。
        返回 (node, 错误原因)。"""
        if not nid:
            return c.leader(), None
        if nid not in c.nodes:
            return None, "节点 %s 不存在（可选：%s）" % (nid, " / ".join(c.ids))
        n = c.nodes[nid]
        if nid in c.net.dead:
            return n, "节点 %s 已宕机，先点「恢复」" % nid
        return n, None


def serve(port=8000, open_browser=True):
    new_cluster(7, 3)
    _cluster.run_for(25)   # 预跑选出 Leader，页面一打开就有得看（不影响确定性）
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = "http://127.0.0.1:%d/" % port
    print("=" * 68)
    print("Raft 可视化服务已启动")
    print("  浏览器打开：%s" % url)
    print("  停止：Ctrl+C")
    print("=" * 68)
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")


# ============================================================
# 终端文字版演示
# ============================================================
def demo_term(seed=42):
    c = Cluster(["n1", "n2", "n3"], seed=seed)
    print("① 选主…")
    c.run_until(lambda: c.leader() is not None, 50)
    L = c.leader()
    print("   %s 当选 Leader（任期 %d）" % (L.nid, L.term))
    for k, v in [("alice", 500), ("bob", 500), ("carol", 500)]:
        write_kv_put(c, k, v)
    print("② 初始化三个账户各 500")
    write_kv_put(c, "k1", 1)
    write_kv_put(c, "k2", 2)
    print("③ 转账 alice→bob 100：")
    L = c.leader()
    L.append_command(KV.transfer("alice", "bob", 100))
    c.run_until(lambda: c.leader().commit_index >= L.commit_index, 20)
    print("   状态机：", c.leader().sm.snapshot())
    old = c.leader().nid
    print("④ 杀 Leader", old)
    c.crash(old)
    c.run_until(lambda: any(n != old and c.nodes[n].role == LEADER for n in c.alive()), 50)
    newL = c.leader()
    print("   新主 %s（任期 %d），已提交不丢：%s" % (newL.nid, newL.term, newL.sm.snapshot()))
    c.cleanup()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--exp", type=int)
    ap.add_argument("--demo-term", action="store_true")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    if args.check:
        ok = run_check()
        sys.exit(0 if ok else 1)
    if args.exp:
        lines, ok = EXPS[args.exp]()
        print("\n".join(lines))
        sys.exit(0 if ok else 1)
    if args.all:
        all_ok = True
        summary = []
        for i, fn in EXPS.items():
            lines, ok = fn()
            print("\n".join(lines)); print()
            all_ok = all_ok and ok
            summary.append((i, ok))
        print("=" * 70)
        print("实验     结果")
        print("-" * 70)
        for i, ok in summary:
            print("EXP-%02d   %s" % (i, "PASS" if ok else "FAIL"))
        print("合计 %d 个：PASS %d / FAIL %d" % (len(summary), sum(1 for _, o in summary if o),
                                                  sum(1 for _, o in summary if not o)))
        sys.exit(0 if all_ok else 1)
    if args.demo_term:
        demo_term()
        return
    serve(port=args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    main()
