"""Controlled, deterministic models of common incidents. No student code is evaluated."""
from collections import Counter
from dataclasses import asdict, dataclass
from math import ceil
import sqlite3
from urllib.parse import parse_qs
import json


@dataclass(frozen=True)
class Case:
    title: str
    domain: str
    level: int
    issue: str
    source: str
    options: list[str]
    explanation: str


CASES = [
    Case("Spring Boot 启动失败", "配置", 1, "本地启动中止，日志最后一行是 Address already in use。团队的网关必须继续运行在 8080 端口。",
         "server:\n  port: 8080\n# gateway → 8080, admin → 8081",
         ["增加启动等待时间", "改用服务目录中空闲的 8090 端口", "改到管理端口 8081"],
         "同一地址的监听端口冲突。用监听列表确认所有者，调整服务端口并同步网关配置。此处只检验端口分配。"),
    Case("请求参数到后端变成空值", "HTTP", 1, "考试记录存在，但根据 examId 查询始终返回空列表。检查编码格式和字段名。",
         "axios.post('/find', { examId: id })\n// Spring MVC\nfind(@RequestParam String examId)",
         ["将接收方式改为 @RequestBody ExamQuery", "将 examId 改名为 exam_id 后仍按表单解析", "把请求体直接当路径参数"],
         "JSON 体要由消息转换器解析。先核对 Content-Type 再用一个实际请求体做契约测试。"),
    Case("数据库连接异常", "数据库", 1, "配置中心显示数据库映射为 127.0.0.1:3307，应用在同一台宿主机运行。服务日志报 Connection refused。",
         "jdbc:mysql://127.0.0.1:3306/exam\n# ports: 3307:3306",
         ["扩大连接池", "增加重试次数", "连接宿主机映射端口 3307"],
         "TCP 目标错误，扩大连接池或重试不会改变目标地址。容器间访问与宿主机访问使用不同端口。"),
    Case("登录后立即失效", "认证", 2, "新签发的会话在下一次请求时就被判定为过期。检查过期时间的单位，边界时刻也要拒绝访问。",
         "long exp = token.expSeconds();\nreturn System.currentTimeMillis() < exp;",
         ["将判断改为毫秒值大于过期时间", "使用 Instant.now().getEpochSecond() < exp", "比较当前秒数 <= exp"],
         "Unix 秒和毫秒相差一千倍。比较双方单位必须一致，恰在过期时刻应判过期。"),
    Case("文件上传失败", "网关", 1, "业务要求支持不超过 8 MiB 的请求，超出必须拒绝。上传 4 MiB 时返回 413。",
         "client_max_body_size 1m;\n# spring.servlet.multipart.max-request-size=8MB",
         ["只把应用上限增至 16 MiB", "把网关上限设为 4 MiB", "网关也设为 8 MiB，保留业务校验"],
         "最小的限制先拦截请求。检查整条上传链路，并分别验证边界内、边界上和边界外。"),
    Case("事务没有回滚", "事务", 2, "扣库存成功后写流水失败，库存却减少了。使用本地 SQLite 运行真实提交和回滚。",
         "@Transactional\nvoid consume() {\n  stock.decrease();\n  try { log.append(); } catch (Exception e) { warn(e); }\n}",
         ["让异常继续传播并统一回滚", "在异常处显式提交", "先提交扣减，再执行流水写入"],
         "捕获异常后正常返回会导致事务提交。让异常触发回滚，并确认所有写操作位于同一事务。"),
    Case("查询结果出现重复数据", "SQL", 2, "每名学生应返回一行并显示所有有效答卷数。第二名学生没有参加考试。使用 SQLite 运行查询。",
         "SELECT s.id, 1 FROM students s\nLEFT JOIN papers p ON p.sid = s.id;",
         ["SELECT DISTINCT s.id, 1 并保留左连接", "按学生分组，使用 LEFT JOIN 和 COUNT(p.id)", "改为内连接，按学生分组并统计"],
         "一对多连接会复制主表行。按学生聚合，保留没有答卷的学生，并统计可能为空的子表主键。"),
    Case("并发请求产生重复订单", "并发", 3, "两个请求在同一时刻读取到不存在的订单。要求同一家庭内请求号唯一，不同家庭可以使用相同请求号。",
         "if (!exists(family, requestId)) {\n  insert(family, requestId);\n}",
         ["只对 requestId 建唯一索引", "延长查询和写入之间的等待时间", "建联合唯一约束，冲突按幂等请求处理"],
         "先查再写存在竞态。测试用交错执行复现两个相同的读取结果，再由 SQLite 约束保证最终状态。"),
    Case("缓存和数据库不一致", "缓存", 3, "食品详情偶尔回到修改之前。复现固定时序，先发起更新，然后有一次并发读取，最后提交并再次读取。",
         "cache.delete(id);\n// concurrent read → cache miss → refill\ndb.commit(update);",
         ["事务提交后再失效缓存", "给旧值设置更长的过期时间", "只更新数据库，保留缓存"],
         "先删除缓存可能让旧值在提交前回填。提交后再失效可修复当前时序，生产环境还要处理删除失败和更晚的并发回填。"),
    Case("接口耗时从 100 ms 涨到 5 s", "性能", 3, "班级成绩列表变慢。检查 SQL 数量。目标是同一批次不超过两条查询，且要保留每位学生。",
         "var users = listUsers();\nfor (User u : users) {\n  u.score = findScore(u.id);\n}",
         ["只展示前 5 名学生", "一次查学生，一次 IN 批量查成绩", "把循环分给 4 个线程"],
         "循环查库产生 N+1，增加线程数不减少 SQL 总量。实验统计实际 SQLite 查询数，不模拟真实线上耗时。"),
    Case("容器部署后无法访问", "部署", 3, "宿主机通过 8080 访问服务被拒绝。服务在容器内监听所有接口的 9000 端口。",
         "services:\n  api:\n    ports: ['9000:8080']\n    environment: { SERVER_PORT: '9000' }",
         ["映射 8080:9000", "映射 8080:8080", "映射 9000:9000"],
         "映射语法是宿主机端口在前，容器监听端口在后。还需要在真实环境验证服务的监听地址和防火墙。"),
    Case("定时提醒重复发送", "调度", 3, "两个副本按天发送过期提醒。每个食品每个日期只能提醒一次，次日必须还能发送。",
         "@Scheduled(cron = \"0 0 9 * * ?\")\nvoid notifyAll() { send(itemId); }",
         ["按机器名和日期去重", "只按食品 ID 去重", "按食品 ID 和日期原子登记后发送"],
         "副本共享业务去重键，并用原子写约束竞争。实际系统还应为发送失败设计重试和状态跟踪。"),
    Case("导出大文件导致内存不足", "内存", 4, "批量导出成绩，最多同时保留 500 行。总行数可能不是批次大小的整数倍。",
         "List<Score> all = listAll();\nworkbook.write(all);",
         ["每批 500 行，未满一批则跳过", "按游标读取，每批 500 行，写出后释放", "分批查询但一直保留前面的结果"],
         "流式写出和有界读取要同时实现。实验统计模型中累计驻留行数和输出行数，不能据此推出 JVM 的实际堆大小。"),
    Case("AI 接口偶发超时", "AI 服务", 3, "只读请求偶尔短暂超时。最多尝试两次，永久失败要返回明确的降级结果。",
         "return client.ask(question);\n// failed requests raise TimeoutException",
         ["捕获超时后始终返回空字符串", "最多重试 10 次，直到成功", "在总时限内重试一次，失败返回降级提示"],
         "对可重试的临时错误设置总时限和尝试上限，避免无限重试。实验用固定超时序列替代对外调用，不消耗 API。"),
    Case("服务运行一段时间后变慢", "资源", 4, "连接池只有 3 个槽位。前几个请求很快，之后不断等待。正常路径和异常路径都必须释放资源。",
         "Connection c = pool.get();\nreturn query(c);",
         ["把池容量扩大为 5", "用 try-with-resources 确保释放", "只在查询成功后释放"],
         "增加容量只能延迟耗尽。资源必须在正常、异常和提前返回时都归还，观察借用和归还计数。"),
]


def catalog():
    return [
        dict(id=f"BUG-{i:03}", **{k: v for k, v in asdict(case).items() if k != "explanation"})
        for i, case in enumerate(CASES, 1)
    ]


def run_case(n: int, choice: int):
    """choice=0 reproduces the incident. Other choices change actual tested behavior."""
    checks = []

    def check(label, result, expected):
        checks.append(dict(label=label, actual=str(result), expected=str(expected), ok=result == expected))

    c = choice
    if n == 1:
        port = [8080, 8080, 8090, 8081][c]
        check(f"注册端口 {port}", port not in {8080, 8081}, True)
    elif n == 2:
        for key in ("007", "A42"):
            payload = json.dumps({"exam_id" if c == 2 else "examId": key})
            fields = json.loads(payload) if c == 1 else ({} if c == 3 else parse_qs(payload))
            check(payload, fields.get("examId"), key)
    elif n == 3:
        addr = ("127.0.0.1", 3307 if c == 3 else 3306)
        check(str(addr), {("127.0.0.1", 3307): "exam"}.get(addr), "exam")
    elif n == 4:
        exp = 1_760_000_000
        for now in (exp - 60, exp, exp + 60):
            check(f"now − exp = {now - exp}s", [now * 1000 < exp, now * 1000 > exp, now < exp, now <= exp][c], now < exp)
    elif n == 5:
        for size in (4, 8, 9):
            limit = min([1, 1, 4, 8][c], 16 if c == 1 else 8)
            check(f"{size} MiB", 200 if size <= limit else 413, 200 if size <= 8 else 413)
    elif 6 <= n <= 8 or n == 10:
        db = sqlite3.connect(":memory:")
        try:
            if n == 6:
                db.executescript("CREATE TABLE stock(q INTEGER); INSERT INTO stock VALUES (5);")
                db.execute("UPDATE stock SET q=q-1")
                if c == 3:
                    db.commit()
                try:
                    db.execute("INSERT INTO missing_log VALUES (1)")
                except sqlite3.OperationalError:
                    if c == 1:
                        db.rollback()
                    else:
                        db.commit()
                check("流水写入失败后的库存", db.execute("SELECT q FROM stock").fetchone()[0], 5)
            elif n == 7:
                db.executescript("CREATE TABLE students(id); CREATE TABLE papers(id,sid); INSERT INTO students VALUES(1),(2); INSERT INTO papers VALUES(10,1),(11,1);")
                select = ["s.id,1", "DISTINCT s.id,1", "s.id,count(p.id)", "s.id,count(p.id)"][c]
                join = "INNER" if c == 3 else "LEFT"
                group = "GROUP BY s.id" if c >= 2 else ""
                rows = db.execute(f"SELECT {select} FROM students s {join} JOIN papers p ON p.sid=s.id {group} ORDER BY s.id").fetchall()
                check("(学生, 有效答卷数)", rows, [(1, 2), (2, 0)])
            elif n == 8:
                db.execute("CREATE TABLE orders(family,request)")
                if c in (1, 3):
                    db.execute("CREATE UNIQUE INDEX uq ON orders(" + ("request" if c == 1 else "family,request") + ")")
                queue = [f for f in (1, 1, 2) if not db.execute("SELECT 1 FROM orders WHERE family=? AND request=42", (f,)).fetchone()]
                db.executemany("INSERT OR IGNORE INTO orders VALUES (?,42)", [(f,) for f in queue])
                check("同请求号的各家庭订单数", db.execute("SELECT family,count(*) FROM orders GROUP BY family ORDER BY family").fetchall(), [(1, 1), (2, 1)])
            else:
                db.executescript("CREATE TABLE users(id); CREATE TABLE scores(id,score);")
                db.executemany("INSERT INTO users VALUES(?)", [(i,) for i in range(50)])
                db.executemany("INSERT INTO scores VALUES(?,?)", [(i, 100 - i) for i in range(50)])
                traced = []
                db.set_trace_callback(traced.append)
                ids = [row[0] for row in db.execute("SELECT id FROM users")]
                if c == 1:
                    ids = ids[:5]
                if c == 2:
                    data = db.execute("SELECT score FROM scores WHERE id IN (" + ",".join("?" * len(ids)) + ")", ids).fetchall()
                else:
                    data = [db.execute("SELECT score FROM scores WHERE id=?", (i,)).fetchone() for i in ids]
                check("返回人数", len(data), 50)
                check("SQL 次数", len(traced), 2)
        finally:
            db.close()
    elif n == 9:
        db_value = 7
        cache = {"a": db_value}
        if c == 0:
            cache.clear()
        cache.setdefault("a", db_value)
        db_value = 6
        if c == 1:
            cache.clear()
        check("提交后读取库存", cache.setdefault("a", db_value), 6)
    elif n == 11:
        host, dest = [(9000, 8080), (8080, 9000), (8080, 8080), (9000, 9000)][c]
        check("GET localhost:8080", {9000: 200}.get({host: dest}.get(8080), 502), 200)
    elif n == 12:
        seen = set()
        sends = Counter()
        for day in (1, 2):
            for node in ("A", "B"):
                key = [None, (node, day), (42,), (42, day)][c]
                if key is None or key not in seen:
                    sends[day] += 1
                    seen.add(key)
        check("每日发送量", dict(sends), {1: 1, 2: 1})
    elif n == 13:
        for rows in (1000, 1701):
            batch = 500 if c else rows
            output = held = peak = 0
            for i in range(ceil(rows / batch)):
                count = min(rows - i * batch, batch)
                held = held + count if c == 3 else count
                peak = max(peak, held)
                if c != 1 or count == batch:
                    output += count
            check(f"{rows} 行的峰值驻留", peak, 500)
            check(f"{rows} 行的实际导出", output, rows)
    elif n == 14:
        for timeouts, expected in ((1, ("成功", 2)), (12, ("降级", 2))):
            attempts = [1, 1, 11, 2][c]
            outcome = ["超时", "", "超时", "降级"][c]
            for i in range(attempts):
                if i >= timeouts:
                    outcome = "成功"
                    break
            check(f"前 {timeouts} 次超时", (outcome, i + 1), expected)
    else:
        cap = 5 if c == 1 else 3
        leased = 0
        for request in range(12):
            if leased == cap:
                break
            leased += 1
            if c == 2 or (c == 3 and request % 2):
                leased -= 1
        check("第 12 次请求后仍占用的连接数", leased, 0)
    return checks
