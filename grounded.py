"""Extract and cite original passages. Does not load any question sets or annotations."""

import re, time, math
from engine import predict, ms
from answer import validate, policy

# Translate everyday vocabulary into documentation terms, without inserting answers.
ALIASES = [
    (r"搜索词|允许不填", "查询参数 可选"),
    (r"交互文档", "Swagger UI"),
    (r"备用文档", "ReDoc"),
    (r"业务变量|模板.*变量", "模板上下文"),
    (r"不小于|至少", "大于等于"),
    (r"客户端.*表单", "Form Data"),
    (r"路由.*分组", "路径操作配置"),
    (r"自定义响应", "自定义响应类"),
    (r"同名|多次出现", "重复"),
    (r"同步测试", "普通测试 TestClient"),
    (r"类.*依赖", "类作为依赖项"),
    (r"会话饼干", "Cookie 设置 Cookie"),
    (r"统一挂|所有接口", "整个应用"),
    (r"查询参数.*必选|必填", "必选参数"),
    (r"测试客户端|TestClient", "测试 发送请求"),
    (r"路径前缀|公共前缀", "APIRouter 前缀"),
    (r"交互文档|备用文档", "文档 URL"),
    (r"标签分组|路由.*分组", "路径操作 标签"),
    (r"跳转", "重定向响应"),
    (r"两个端口|跨域", "源"),
    (r"怎么.*命名|叫什么", "名称"),
    (r"从头|重读", "开头 再次读取"),
    (r"断开|连接关闭", "断开连接"),
    (r"饼干", "Cookie"),
    (r"中间层", "中间件"),
    (r"网址", "URL"),
    (r"登录凭证", "凭据"),
    (r"网页脚本", "浏览器客户端"),
    (r"短横线", "连字符"),
    (r"文档里", "文档用户界面"),
    (r"浏览器跳转", "重定向"),
    (r"文件夹", "静态文件目录"),
    (r"头部字段|自定义头", "headers"),
    (r"数据库会话|收尾", "依赖项 退出 清理"),
    (r"所有接口|应用层", "全局依赖项"),
    (r"接口说明", "路径操作描述"),
    (r"接口", "路径操作"),
    (r"测试客户端", "TestClient"),
    (r"后台工作", "后台任务"),
    (r"固定路由|动态路由", "路径参数 顺序"),
    (r"分组.*顺序|分组.*次序", "标签元数据 顺序"),
    (r"默认.*不填|允许不填", "可选查询参数"),
    (r"改返回内容", "修改响应"),
    (r"限制返回|输出字段", "响应模型过滤"),
    (r"邮件", "后台任务"),
    (r"大视频|几百兆", "上传大文件"),
    (r"不超过", "小于等于"),
    (r"新建资源", "已创建"),
    (r"断连|断线", "断开连接"),
    (r"外部依赖", "覆盖依赖"),
]


def expand(q):
    terms = list(
        dict.fromkeys(
            v for p, v in ALIASES if re.search(p, q) and v.lower() not in q.lower()
        )
    )
    return (q + " " + " ".join(terms[:3])).strip()


def private(q):
    return bool(
        re.search(
            "今天|昨日|今早|本周|昨天|上周|上个月|昨晚|现网|当前|真实|实际|生产环境|我司|我们|公司|线上网关",
            q,
        )
        and re.search(
            "多少|哪[份个些一]|几[个封秒次]|多大|多久|谁|上限|实际|原因|P95|是什么|叫什么|最高|最低",
            q,
            re.I,
        )
        and not re.search("如何|怎么|怎样|默认|能否|教程|示例", q)
    )


def identifiers(s):
    return set(re.findall(r"[a-z][a-z0-9_]+|\d{2,}", s.lower())) - {
        "fastapi",
        "python",
        "http",
        "api",
    }


def search(e, q, mode="D", depth=20):
    actual = expand(q)
    result = e.search(actual, mode, depth)
    result.update(query=q, retrieval_query=actual)
    return result


def windows(row):
    lines = [s.strip() for s in row["text"].splitlines() if s.strip()]
    for i, s in enumerate(lines):
        if not 4 <= len(s) <= 260 or re.search(r"https?://|\[\d+\]|^[$<>{#]", s):
            continue
        if not re.search("[一-龥]", s) and not re.search(
            r'^(?:raise |await |[A-Za-z_.]+\s*=\s*(?:\{\}|\{"extra")|\w+\s*:\s*Annotated\[|@\w+\.\w+\(\))',
            s,
        ):
            continue
        if re.search(
            "在深入探究|对此，我们可以|让我们来|上面我们|就是这样|放心，|接下来，我们|举个例子|也许你会|例如，在这个示例",
            s,
        ):
            continue
        if re.match(
            r"^(from |import |app = |return |class |@app\.(?:get|post|put|delete)\(|async def |def )",
            s,
        ):
            continue
        if re.search(r"^(例如|示例|小结|技术细节|请注意)[：:]?$", s):
            continue
        prev = lines[i - 1] if i else ""
        if (
            prev
            and len(prev) < 70
            and re.search("[一-龥]", prev)
            and (
                re.match(
                    r"它|该|这里|这样|上述|这时|此时|这与|如果未|因此|这意味|可以通过|可以使用参数|你可以使用参数",
                    s,
                )
                or len(s) < 14
                or prev.endswith("：")
            )
        ):
            if "http" not in prev and not re.search(r"\[\d+\]", prev):
                s = prev + "\n" + s
        if (
            i + 1 < len(lines)
            and s.endswith(("：", ":"))
            and re.search("参数|设置|传入", s)
        ):
            match = re.search(r"[a-zA-Z_]\w*=True", lines[i + 1])
            if match and match.group().split("=")[0] in s:
                yield s + "\n" + lines[i + 1]
        yield s
        if i + 1 < len(lines):
            nxt = lines[i + 1]
            if (
                len(s) + len(nxt) < 180
                and "http" not in nxt
                and re.search("[一-龥]", nxt)
                and not re.search(r"\[\d+\]", nxt)
            ):
                if (
                    re.match(
                        "可以通过|它|这个|这时|你可以在|这样|如果未|在响应|在请求|因此|但|然后|例如|同样|那么|你可以使用|这里|也可以|要在|而且",
                        nxt,
                    )
                    or len(s) < 36
                ):
                    yield s + "\n" + nxt


def grams(s):
    s = s.lower()
    return set(re.findall(r"(?=([一-龥]{2}))", s)) | identifiers(s)


def parts(q):
    clauses = [s.strip("，。 ") for s in re.split("[？?；;]", q) if s.strip("，。 ")]
    return clauses[:3] if len(clauses) > 1 else [q]


def definition_weight(text, terms):
    """Prefer an actual definition over a passing mention in another example."""
    for line in text.lower().splitlines():
        for term in terms:
            if re.match(r'^["‘“]?' + re.escape(term) + r'["’”]?\s*(?:[：:]| - )', line):
                return 3.4
    return 0


def extract(q, items, ids):
    start = time.perf_counter()
    pool = [items[c] for c in ids[:15]]
    points = parts(q)
    if len(points) == 1:
        pair = re.search(
            r"(?P<a>[^，。？、]{1,40}?)(?:和|与|且)(?P<b>[^，。？、]{1,20}?)(?P<end>，?分别|各在|，.*哪两)",
            q,
        )
        if pair:
            a, b = pair.group("a").strip(), pair.group("b").strip()
            # Keep a shared subject for two parallel clauses.
            prefix = q[: pair.start()]
            m = re.search(
                r"^(.*(?:提交|声明|设置|支持|接收|依赖中|中的|对于|使用|包含|指定|要求数值))(.+)$",
                a,
            )
            if m:
                prefix += m[1]
                a = m[2]
            end = q[pair.end() :].replace("哪两个", "哪个")
            points = [prefix + term + end for term in (a, b)]

    def finish(ctx, payload, scored=None, method="原文抽取"):
        out = validate(payload, ctx)
        return dict(
            **out,
            provider="extract",
            method=method,
            points=points,
            context=[r["chunk_id"] for r in ctx],
            usage={"calls": 0},
            generation_ms=ms(start),
            evidence_scores=scored or [],
        )

    if re.search(r"UploadFile|上传文件|文件指针", q, re.I) and re.search(
        "开头|从头|再读|再次读取|重读|重置|回到起点", q
    ):
        for r in pool:
            for line in r["text"].splitlines():
                if "seek(0)" in line and "开头" in line and "await" in line:
                    return finish(
                        [r], dict(claims=[dict(text=line, refs=[1])], missing=[])
                    )
        return finish([], dict(claims=[], missing=["未找到文件指针复位的异步示例。"]))
    if private(q):
        return finish(
            [],
            dict(
                claims=[],
                missing=[
                    "官方教程无法确定你们的现场值，请提供对应的部署配置、业务记录或该时段的监控日志。"
                ],
            ),
            method="规则",
        )
    if re.search("大视频|大文件|几百兆|上传.*内存", q):
        p = policy(q, pool)
        if p and (p["claims"] or any("缺少依据" in gap for gap in p["missing"])):
            ctx = [pool[c["refs"][0] - 1] for c in p["claims"]]
            for i, c in enumerate(p["claims"], 1):
                c["refs"] = [i]
            return finish(ctx, p, method="规则")
    opts = {}
    for pos, r in enumerate(pool):
        for line in windows(r):
            key = (r["heading_path"], line)
            opts.setdefault(key, (r, pos))
    if not opts:
        return finish([], dict(claims=[], missing=["未找到可引用的说明。"]))
    choices = list(opts)
    excerpts = [h.split(" › ")[0] + "。" + s for h, s in choices]
    ctx = []
    claims = []
    missing = []
    log = []
    seen = []
    for part in points:
        query = expand(part)
        signals = identifiers(part)
        scores = predict(excerpts, query)
        # A rare identifier is more informative than the name of the framework.
        rare = {
            t
            for t in signals
            if 0
            < sum(t in identifiers(txt) for _, txt in choices)
            <= max(8, len(choices) // 6)
        }
        expanded = grams(query) - grams(part)
        ranked = []
        for (h, s), score in zip(choices, scores):
            r, pos = opts[h, s]
            literal = len(identifiers(s) & signals)
            topic = len(identifiers(h) & signals)
            overlap = len(grams(s) & grams(part))
            weight = (
                float(score)
                + min(2, literal) * 1.1
                + min(2, topic) * 0.45
                + min(overlap, 8) * 0.15
                - 0.68 * math.log1p(pos)
            )
            weight += min(3, len(expanded & grams(s))) * 0.65
            if rare and identifiers(s) & rare:
                weight += 2.1
            if ctx and len(points) > 1 and ctx[0]["doc_id"] == r["doc_id"]:
                weight += 1.9
                if ctx[0]["anchor"] == r["anchor"]:
                    weight += 0.7
            if re.search("(?:何时|什么时候|区别|分别|结束|影响)", part) and any(
                s.lower().startswith(
                    ('"' + t + '" ', '"' + t + '"：', t + " ", t + "：")
                )
                for t in signals
            ):
                weight += 3.2
            if re.search("大于|小于", query) and re.search("^(?:[a-z]{2})：", s):
                op = re.search("大于等于|小于等于|大于|小于", query)[0]
                if "：" + op + "（" in s:
                    weight += 5
            if (
                re.search("必选|可选|允许不填", query)
                and re.search("要把|只想|如果|即可声明", s)
                and "默认值" in s
            ):
                weight += 3
            if "无内容" in part and "无内容" in s:
                weight += 2.5
            if re.search("例如|示例|就是：|本例", s) and not re.search(
                "示例|例子|举例", q
            ):
                weight -= 0.6
            if re.search("如何|怎么|怎样|哪个|什么|哪些", part) and re.search(
                "(?:传递|传入|传一个|可以使用|要使用|即可|可以通过|需要|只需|使用参数|你可以将)",
                s,
            ):
                weight += 0.65
            if len(points) > 1 and identifiers(s) - signals:
                weight += 0.5
            if len(points) > 1 and re.search("^.+?[：:]|使用|包含", s):
                weight += 0.4
            weight += definition_weight(s, signals)
            if re.search("为什么|为何|原因", part) and re.search(
                "因为|由于|原因|因此", s
            ):
                weight += 2.2
            if re.search("如何|怎么|怎样", part) and re.search(
                "就不要|只需|可以通过|就要|需要将|即可声明", s
            ):
                weight += 2.6
            if "最后" in part and "最后" in s:
                weight += 1.4
            if (
                re.search("哪个|什么|靠什么", part)
                and re.search("[a-zA-Z]+_[a-zA-Z]+", s)
                and re.search("使用|用于|传递", s)
            ):
                weight += 0.7
            if (
                ctx
                and len(points) > 1
                and not signals
                and ctx[0]["doc_id"] == r["doc_id"]
            ):
                weight += 2
            if not re.search("[一-龥]", s):
                weight -= 2.6
            if re.search("版本|从哪|默认|什么时候", part) and re.search(
                r"\d+\.\d+\.\d+|默认", s
            ):
                weight += 1
            if re.search("怎么|如何|哪个|参数|什么|哪些|声明|设置", part) and re.search(
                r"\w+=|参数 |使用 |\.[a-z]+\(|声明为", s
            ):
                weight += 0.85
            if re.search(
                r"默认|先后|顺序|必选|禁止|禁用|关闭|目录|前缀|后台|重复|表单|类|何时|字段|类型|标签|参数|修改|状态码|返回值|媒体|独立|继承|间件|处理器",
                part,
            ):
                weight += sum(
                    1.1
                    for token in set(
                        re.findall(
                            "默认|先后|顺序|必选|禁止|禁用|关闭|目录|前缀|后台|重复|表单|类|字段|标签|修改|状态码|返回值|媒体|独立|继承|中间件|处理器",
                            part,
                        )
                    )
                    if token in s
                )
            if (
                re.search("哪个参数|哪些参数|怎么|如何|怎样|什么参数", part)
                and identifiers(s) - signals
            ):
                weight += 0.45
            if re.search("会话|Cookie|饼干", part, re.I) and "cookie" in s.lower():
                weight += 0.7
            if re.search("示例中|本例中|注意|例如", s):
                weight -= 0.2
            if re.search("哪个参数|什么参数", part) and re.search(
                "参数.*传入|传入.*参数", s
            ):
                weight += 1.2
            if len(s) > 135:
                weight -= 0.6
            if s.endswith(("：", ":")):
                weight -= 0.75
            ranked.append((round(weight, 3), s, r))
        ranked.sort(key=lambda x: -x[0])
        log.append(
            [dict(score=a, quote=b, chunk_id=r["chunk_id"]) for a, b, r in ranked[:5]]
        )
        if ranked[0][0] < -3.6 or (
            not grams(part) & grams(ranked[0][1] + " " + ranked[0][2]["heading_path"])
            and ranked[0][0] < -1
        ):
            missing.append("缺少可靠依据：" + part)
            continue
        count = 0
        if seen and any(ranked[0][1] in x for x in seen):
            continue
        for a, s, r in ranked:
            if a < ranked[0][0] - 2.8 or (
                count and (len(points) > 1 or a < ranked[0][0] - 1.10)
            ):
                break
            if any(
                set(s.splitlines()) & set(x.splitlines())
                or s in x
                or x in s
                or len(grams(x) & grams(s)) / max(1, len(grams(x) | grams(s))) > 0.65
                for x in seen
            ):
                continue
            if (
                count
                and r["doc_id"] != ctx[0]["doc_id"]
                and not re.search("分别|以及|同时|和|还要", q)
            ):
                continue
            if r not in ctx:
                ctx.append(r)
            if not all(line in r["text"] for line in s.splitlines()):
                continue
            claims.append(dict(text=s, refs=[ctx.index(r) + 1]))
            seen.append(s)
            count += 1
            if count == 2 or len(claims) >= 3:
                break
        if (
            not count
            and len(points) > 1
            and not any(
                set(ranked[0][1].splitlines()) & set(x.splitlines()) for x in seen
            )
        ):
            missing.append("请复核：" + part)
    return finish(ctx, dict(claims=claims, missing=missing), log)
